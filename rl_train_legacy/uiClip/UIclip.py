import torch
from PIL import Image
from transformers import CLIPProcessor, CLIPModel, CLIPConfig
from safetensors.torch import load_file
import os

class UIClipScorer:
    PROMPT_TEMPLATES = {
        "overall": {
            "good": "ui screenshot. well-designed. {}",
            "poor": "ui screenshot. poor design. {}"
        },
        "layout": {
            "good": "ui screenshot. balanced layout. good alignment. {}",
            "poor": "ui screenshot. cluttered layout. misalignment. {}"
        },
        "typography": {
            "good": "ui screenshot. readable text. good typography. {}",
            "poor": "ui screenshot. unreadable text. bad typography. {}"
        },
        "simplicity": {
            "good": "ui screenshot. clean and simple. {}",
            "poor": "ui screenshot. complex and busy. {}"
        }
    }

    def __init__(self, model_path=None, device=None):
        self.device = device if device else ("cuda" if torch.cuda.is_available() else "cpu")
        self.img_size = 224
        self.logit_scale = 100
        self.normalize_scoring = True
        
        # 确定模型路径
        if model_path is None:
            current_dir = os.path.dirname(os.path.abspath(__file__))
            model_path = os.path.join(current_dir, "model", "model.safetensors")
            
        print(f"Loading UIClip model from {model_path}...")
        
        # 1. 加载官方ViT-B-32配置，初始化模型结构
        config = CLIPConfig.from_pretrained("openai/clip-vit-base-patch32")
        self.model = CLIPModel(config).to(self.device)
        
        # 2. 加载UIClip微调的safetensors权重
        if os.path.exists(model_path):
            state_dict = load_file(model_path)
            self.model.load_state_dict(state_dict)
        else:
            print(f"Warning: Model file not found at {model_path}. Using random weights or base CLIP if not loaded.")
            # Depending on requirement, we might want to raise error. 
            # For now, let's assume the user has the file as in original script.
            
        self.model.eval()
        
        # 3. 加载预处理器
        self.processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
        print("UIClip model loaded successfully.")

    def _preresize_image(self, image, image_size):
        aspect_ratio = image.width / image.height
        if aspect_ratio > 1:
            image = image.resize((int(aspect_ratio * image_size), image_size))
        else:
            image = image.resize((image_size, int(image_size / aspect_ratio)))
        return image

    def _slide_window_over_image(self, image, img_size):
        image = self._preresize_image(image, img_size)
        width, height = image.size
        square_size = min(width, height)
        longer_dim = max(width, height)
        
        # Avoid division by zero if longer_dim == square_size
        div_val = max(1, (longer_dim // square_size - 1))
        step_size = (longer_dim - square_size) // div_val
        
        crops = []
        # Handle case where step_size might be 0 (square image)
        if step_size == 0:
             crops.append(image.crop((0, 0, square_size, square_size)))
             return crops

        for y in range(0, height - square_size + 1, step_size if height > width else square_size):
            for x in range(0, width - square_size + 1, step_size if width > height else square_size):
                crops.append(image.crop((x, y, x + square_size, y + square_size)))
        return crops

    def calculate_score(self, image_input, description="A easily read page", dimensions=None):
        """
        计算UI设计质量分数
        :param image_input: 图片路径 或 PIL.Image 对象
        :param description: UI的自然语言描述
        :param dimensions: list of strings, default None (uses ["overall"])
        :return: 包含各维度分数的字典
        """
        if dimensions is None:
            dimensions = ["overall"]
            
        # Validate dimensions
        valid_dims = []
        for d in dimensions:
            if d in self.PROMPT_TEMPLATES:
                valid_dims.append(d)
            else:
                print(f"Warning: Dimension '{d}' not found in templates. Skipping.")
        
        if not valid_dims:
            print("No valid dimensions provided.")
            return None

        if isinstance(image_input, str):
            try:
                image = Image.open(image_input).convert("RGB")
            except Exception as e:
                print(f"Error opening image {image_input}: {e}")
                return None
        else:
            image = image_input.convert("RGB")
            
        # --- 提取图像特征 ---
        crops = self._slide_window_over_image(image, self.img_size)
        
        # Ensure crops is not empty
        if not crops:
            print("No crops generated.")
            return None

        image_inputs = self.processor(images=crops, return_tensors="pt").to(self.device)
        with torch.no_grad():
            image_features = self.model.get_image_features(**image_inputs)
        image_embedding = image_features.mean(dim=0, keepdim=True)  # B=1 x D
        
        # --- 构造文本特征 ---
        texts = []
        for d in valid_dims:
            tmpl = self.PROMPT_TEMPLATES[d]
            texts.append(tmpl["good"].format(description))
            texts.append(tmpl["poor"].format(description))
            
        inputs = self.processor(text=texts, return_tensors="pt", padding=True).to(self.device)
        
        with torch.no_grad():
            text_features = self.model.get_text_features(**inputs)
            
        # --- 归一化 & 得分计算 ---
        image_embedding /= image_embedding.norm(dim=-1, keepdim=True)
        text_features /= text_features.norm(dim=-1, keepdim=True)
        
        # image_embedding: 1 x D
        # text_features: (2*K) x D
        # scores: 1 x (2*K)
        scores = (self.logit_scale * image_embedding @ text_features.t())
        
        # Reshape to K x 2
        scores = scores.view(-1, 2) # K x 2
        probs = scores.softmax(dim=-1) # K x 2
        
        results = {}
        for i, d in enumerate(valid_dims):
            results[d] = {
                "good": probs[i, 0].item(),
                "poor": probs[i, 1].item()
            }
            
        return results

# 为了保持向后兼容或方便直接调用，也可以提供一个简单的函数
# 但要注意这会每次都重新加载模型，效率较低。
# 建议使用类的实例。

if __name__ == "__main__":
    # 示例用法
    scorer = UIClipScorer()
    
    # 使用原始代码中的示例路径
    test_image_path = r"C:\songql\songql2 (2)\RL\src\v3\uiClip\new_layout_img\screenshots"
    description = "A easily read page"
    
    # 存储所有结果，格式：
    # {
    #   "filename": "xxx.png",
    #   "total_good": 0.0,
    #   "details": { "overall": 0.x, "layout": 0.x, ... }
    # }
    results_list = []

    # 获取文件列表
    if os.path.exists(test_image_path):
        file_list = sorted(os.listdir(test_image_path))
        
        for img_name in file_list:
            img_path = os.path.join(test_image_path, img_name)
            
            if os.path.isfile(img_path):
                print(f"\n--- Processing {img_name} ---")
                all_dims = list(scorer.PROMPT_TEMPLATES.keys())
                scores_all = scorer.calculate_score(img_path, description, dimensions=all_dims)
                
                if scores_all:
                    total_good = 0.0
                    details_good = {}
                    
                    for dim, vals in scores_all.items():
                        good_score = vals['good']
                        total_good += good_score
                        details_good[dim] = good_score
                        
                        print(f"Dimension: {dim.capitalize()}")
                        print(f"  Good: {good_score:.4f}")
                        print(f"  Poor: {vals['poor']:.4f}")
                    
                    print(f"Total Score: {total_good:.4f}")
                    
                    results_list.append({
                        "filename": img_name,
                        "total_good": total_good,
                        "details": details_good
                    })
            else:
                print(f"Skipping non-file: {img_name}")

        # --- 输出统计结果 ---
        print("\n" + "="*50)
        print("TOP 10 IMAGES BY TOTAL GOOD SCORE")
        print("="*50)
        
        # 按总分降序排序
        results_list.sort(key=lambda x: x["total_good"], reverse=True)
        
        for i, res in enumerate(results_list[:10]):
            print(f"{i+1}. {res['filename']}: {res['total_good']:.4f}")
            
        print("\n" + "="*50)
        print("TOP 10 IMAGES BY CATEGORY")
        print("="*50)
        
        all_dims = list(scorer.PROMPT_TEMPLATES.keys())
        for dim in all_dims:
            print(f"\n--- Top 10 for {dim.capitalize()} ---")
            # 按该维度分数降序排序
            # 注意：有些图片可能因为某些原因没有分数（虽然上面逻辑保证了有），加个get以防万一
            sorted_by_dim = sorted(results_list, key=lambda x: x["details"].get(dim, -1), reverse=True)
            
            for i, res in enumerate(sorted_by_dim[:10]):
                score = res["details"].get(dim, 0)
                print(f"{i+1}. {res['filename']}: {score:.4f}")

    else:
        print(f"Test image directory not found at {test_image_path}")