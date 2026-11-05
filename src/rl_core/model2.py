import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Optional, Set

# ==========================================
# 1. 基础组件 (Basic Components)
# ==========================================

class ResidualMLPBlock(nn.Module):
    """
    带 LayerNorm 和 Dropout 的残差 MLP 块。
    结构: Input -> LN -> Linear -> GELU -> Dropout -> Linear -> + Residual
    """
    def __init__(self, input_dim, hidden_dim, dropout_rate=0.1):
        super().__init__()
        self.layer_norm = nn.LayerNorm(input_dim)
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout_rate),
            nn.Linear(hidden_dim, input_dim), # 投影回原维度以进行残差相加
            nn.Dropout(dropout_rate)
        )

    def forward(self, x):
        residual = x
        x = self.layer_norm(x)
        x = self.net(x)
        return x + residual

# ==========================================
# 2. 特征编码器 (State Encoder)
# ==========================================

class StateEncoderV7(nn.Module):
    def __init__(self, 
                 num_element_types: int = 100, 
                 num_card_types: int = 20, 
                 num_labels: int = 7, 
                 embed_dim: int = 16):
        """
        负责将字典形式的 State 转换为扁平的 Tensor。
        """
        super().__init__()
        
        # --- A. ID Embeddings ---
        # 元素类型 (e.g., h1, p, img)
        self.elem_embed = nn.Embedding(num_element_types, embed_dim)
        # 卡片类型 (e.g., heroCard, feedListCard)
        self.card_embed = nn.Embedding(num_card_types, embed_dim)
        
        # --- B. Label Status Projection ---
        # 输入: [Batch, N_labels * 2] (每个标签 2 位: Used/Blocked)
        # 输出: [Batch, embed_dim]
        self.status_input_dim = num_labels * 2 
        self.status_proj = nn.Sequential(
            nn.Linear(self.status_input_dim, embed_dim),
            nn.LayerNorm(embed_dim),
            nn.GELU()
        )
        
        # --- C. 连续/二值特征维度统计 ---
        # 这些维度必须与 state_rl.py 中的定义严格一致
        self.dim_num = 2        # [char_share, char_len_norm]
        self.dim_binary = 10    # Semantic Flags
        self.dim_struct = 10    # Structure Flags
        self.dim_ctx_num = 4    # Context Stats
        self.dim_ctx_type = num_element_types # Context Histogram
        
        # 计算直接拼接部分的维度
        self.concat_dim = (self.dim_num + self.dim_binary + self.dim_struct + 
                           self.dim_ctx_num + self.dim_ctx_type)
        
        # --- 总输出维度 ---
        # ElementEmb + CardEmb + StatusProj + DirectConcat
        self.output_dim = embed_dim + embed_dim + embed_dim + self.concat_dim

    def forward(self, state_dict):
        # 1. Embeddings
        # 确保输入是 LongTensor
        e_elem = self.elem_embed(state_dict['Element Type ID']) # [B, 16]
        e_card = self.card_embed(state_dict['Card Type ID'])    # [B, 16]
        
        # 2. Label Status Projection
        # 确保输入是 FloatTensor
        f_status = self.status_proj(state_dict['Label Status Vector']) # [B, 16]
        
        # 3. Direct Concatenation (Raw Features)
        f_raw = torch.cat([
            state_dict['Num'],          # [B, 2]
            state_dict['Binary'],       # [B, 10]
            state_dict['Struct'],       # [B, 10]
            state_dict['Ctx Num'],      # [B, 4]
            state_dict['Ctx Type']      # [B, 100]
        ], dim=1)
        
        # 4. Global Fusion
        return torch.cat([e_elem, e_card, f_status, f_raw], dim=1)

# ==========================================
# 3. 策略头与价值头 (Heads)
# ==========================================

class MultiItemCardHead(nn.Module):
    """特殊的双输出头：决定是否开启新 Item + 选择标签（commonStyle* 多条目卡）"""
    def __init__(self, hidden_dim, num_actions):
        super().__init__()
        self.new_item_head = nn.Linear(hidden_dim, 2)  # Binary: Yes/No
        self.label_head = nn.Linear(hidden_dim, num_actions)

    def forward(self, x):
        return self.new_item_head(x), self.label_head(x)


# 兼容旧名
FeedListCardHead = MultiItemCardHead


def _is_multi_item_card(card_name: str) -> bool:
    try:
        from .env import is_multi_item_card
        return is_multi_item_card(card_name)
    except ImportError:
        try:
            from env import is_multi_item_card
            return is_multi_item_card(card_name)
        except ImportError:
            return card_name in {
                "feedListCard",  # 兼容旧 checkpoint 名
            }
class CriticHead(nn.Module):
    """价值评估头"""
    def __init__(self, hidden_dim):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(hidden_dim, 64),
            nn.Tanh(), # Tanh 在 Critic 中常见，用于归一化价值幅度
            nn.Linear(64, 1)
        )

    def forward(self, x):
        return self.net(x)

# ==========================================
# 4. 主 Agent 网络 (Main Network)
# ==========================================

class EnhancedTokenActorCriticV7(nn.Module):
    def __init__(self, 
                 # 维度配置
                 num_element_types=100,
                 num_card_types=20,
                 num_labels=7,
                 action_dims: dict = None, # {'heroCard': 7, 'feedListCard': 5...}
                 force_multi_item_cards: Optional[Set[str]] = None,
                 # 网络超参
                 hidden_dim=512, 
                 num_res_blocks=3):
        super().__init__()
        
        self.action_dims = action_dims if action_dims else {}
        self.force_multi_item_cards = set(force_multi_item_cards or [])
        
        # --- 1. 特征编码 ---
        self.state_encoder = StateEncoderV7(
            num_element_types=num_element_types,
            num_card_types=num_card_types,
            num_labels=num_labels,
            embed_dim=16
        )
        
        # 自动获取编码后的维度 (例如: 174)
        input_dim = self.state_encoder.output_dim
        
        # --- 2. 共享骨干网络 (Shared Backbone) ---
        self.shared_net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.GELU(),
            # 堆叠残差块
            *[ResidualMLPBlock(hidden_dim, hidden_dim) for _ in range(num_res_blocks)]
        )
        
        # --- 3. 多头策略 (Policy Heads) ---
        # 使用 ModuleDict 管理不同 Card 的 Head
        self.policy_heads = nn.ModuleDict()
        for card_name, num_actions in self.action_dims.items():
            # ModuleDict 键不能含特殊字符，用安全键；forward 时再映射
            safe_key = card_name.replace('[', '').replace(']', '').replace(':', '_')
            if card_name in self.force_multi_item_cards or _is_multi_item_card(card_name):
                self.policy_heads[safe_key] = MultiItemCardHead(hidden_dim, num_actions)
            else:
                self.policy_heads[safe_key] = nn.Linear(hidden_dim, num_actions)
        self._card_to_head_key = {
            name: name.replace('[', '').replace(']', '').replace(':', '_')
            for name in self.action_dims
        }                
        # --- 4. 价值头 (Critic) ---
        self.critic_head = CriticHead(hidden_dim)
        
        # 初始化权重
        self.apply(self._init_weights)

    def _init_weights(self, m):
        if isinstance(m, (nn.Linear, nn.Embedding)):
            # 正交初始化有助于 RL 训练稳定
            nn.init.orthogonal_(m.weight, gain=1.414) 
            if hasattr(m, 'bias') and m.bias is not None:
                nn.init.zeros_(m.bias)

    def forward(self, state_dict, card_type_name: str):
        """
        Args:
            state_dict: 预处理好的 Tensor 字典 (Batch 形式)
            card_type_name: 当前批次对应的卡片名称 (e.g. 'heroCard')
                            注意：目前假设一个 Batch 内的 Card Type 是一致的
        Returns:
            logits: 动作概率 Logits (未 Softmax)
            value: 状态价值 V(s)
        """
        
        # 1. 编码 State
        features = self.state_encoder(state_dict) # [Batch, Input_Dim]
        
        # 2. 提取特征
        h = self.shared_net(features) # [Batch, Hidden_Dim]
        
        # 3. 计算 Value
        value = self.critic_head(h)   # [Batch, 1]
        
        # 4. 计算 Policy Logits
        head_key = self._card_to_head_key.get(card_type_name, card_type_name)
        if head_key not in self.policy_heads:
            raise ValueError(f"Unknown card type: {card_type_name}")

        head = self.policy_heads[head_key]

        if card_type_name in self.force_multi_item_cards or _is_multi_item_card(card_type_name):
            # 返回元组 (new_item_logits, label_logits)
            logits = head(h)
        else:
            # 返回 Tensor [Batch, N_actions]
            logits = head(h)            
        return logits, value
