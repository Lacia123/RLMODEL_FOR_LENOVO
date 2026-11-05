"""
env2.collate
-------------
将多元素状态字典批量化为张量，供策略前向使用。
提供两套接口：
- collate_states：旧版策略头使用（LabelPolicy）
- collate_states_v7：适配 EnhancedTokenActorCriticV7（model2）
"""

def collate_states(states):
    import torch
    num = torch.tensor([s["num"] for s in states], dtype=torch.float32)
    binary = torch.tensor([s["binary"] for s in states], dtype=torch.float32)
    struct = torch.tensor([s["struct"] for s in states], dtype=torch.float32)
    ctx = torch.tensor([s["ctx_num"] for s in states], dtype=torch.float32)
    used = torch.tensor([s.get("used_mask", [0.0]*0) for s in states], dtype=torch.float32)
    type_ids = torch.tensor([s["type_id"] for s in states], dtype=torch.long)
    ctx_type_ids = torch.tensor([s["ctx_type"] for s in states], dtype=torch.long)
    return {
        "num": num,
        "binary": binary,
        "struct": struct,
        "ctx": ctx,
        "used": used,
        "type_ids": type_ids,
        "ctx_type_ids": ctx_type_ids,
    }

def collate_states_v7(states):
    """
    将一批 RL 状态字典打包为张量，供 EnhancedTokenActorCriticV7 使用。
    输入：
        states: List[Dict]，每个元素是单个元素的状态字典，由 state_rl 构建。
    输出：
        一个字典，每个键对应模型所需的一类特征张量。
    """
    import torch
    try:
        from .env import CARD_ACTION_LABELS
        from .state_rl import TYPE_LIST
    except ImportError:
        from env import CARD_ACTION_LABELS
        from state_rl import TYPE_LIST
    # 1. 构建 CardType 到整数 ID 的映射（使用 CARD_ACTION_LABELS 的 key 顺序，保证稳定）
    card_types = list(CARD_ACTION_LABELS.keys())
    card_type_to_id = {ct: i for i, ct in enumerate(card_types)}
    # 2. 统计所有 CardType 中标签数量的最大值，用于统一 Label Status 向量长度
    max_labels = max(len(v) for v in CARD_ACTION_LABELS.values())
    # 3. 元素类型与卡片类型 ID（批量）
    #    - type_id：元素本身类型（h1/paragraph/li/...）对应的整数索引
    #    - card_type：所在卡片类型映射成整数 ID
    elem_type_ids = torch.tensor([s["type_id"] for s in states], dtype=torch.long)
    card_type_ids = torch.tensor([card_type_to_id.get(s.get("card_type"), 0) for s in states], dtype=torch.long)

    
    # 4. 构造 Label Status 向量
    #    每个标签用两个浮点数表示 [used, blocked]，全部标签展平成一维列表
    #    最终长度固定为 max_labels * 2（不足补 0，超出则截断）
    status_vecs = []
    for s in states:
        ls = s.get("label_status", [])
        vec = []
        for item in ls:
            vec.extend([float(item.get("used", 0)), float(item.get("blocked", 0))])
        need = max_labels * 2 - len(vec)
        if need > 0:
            # 当前卡片的标签数不足最大值，用 0 填充尾部
            vec.extend([0.0] * need)
        elif need < 0:
            # 标签过多时，只保留前 max_labels 个标签对应的状态
            vec = vec[:max_labels * 2]
        status_vecs.append(vec)
    status_tensor = torch.tensor(status_vecs, dtype=torch.float32)
    # 5. 其余数值特征批量化：
    #    - num：数值特征（比例、计数等）
    #    - binary：二值特征（是否某种属性）
    #    - struct：结构特征（层级、位置等）
    #    - ctx_num：上下文的数值统计特征
    #    - ctx_type：上下文的类型分布特征
    num = torch.tensor([s["num"] for s in states], dtype=torch.float32)
    binary = torch.tensor([s["binary"] for s in states], dtype=torch.float32)
    struct = torch.tensor([s["struct"] for s in states], dtype=torch.float32)
    ctx_num = torch.tensor([s["ctx_num"] for s in states], dtype=torch.float32)
    ctx_type = torch.tensor([s["ctx_type"] for s in states], dtype=torch.float32)
    # 6. 以固定的键名返回，方便模型前向根据键名取对应张量
    return {
        "Element Type ID": elem_type_ids,
        "Card Type ID": card_type_ids,
        "Label Status Vector": status_tensor,
        "Num": num,
        "Binary": binary,
        "Struct": struct,
        "Ctx Num": ctx_num,
        "Ctx Type": ctx_type,
    }
