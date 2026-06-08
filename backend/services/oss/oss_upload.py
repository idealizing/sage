import os
import uuid
from datetime import datetime
from qcloud_cos import CosConfig, CosS3Client
from dotenv import load_dotenv

load_dotenv()

class OSSService:
    def __init__(self):
        self.secret_id = os.getenv("COS_SECRET_ID")
        self.secret_key = os.getenv("COS_SECRET_KEY")
        self.region = os.getenv("COS_REGION")
        self.bucket = os.getenv("COS_BUCKET")
        
        # 校验一下关键变量是否存在，防止启动后报错难排查
        if not all([self.secret_id, self.secret_key, self.bucket]):
            raise ValueError("❌ 错误：COS 相关环境变量缺失，请检查 .env 文件")

        # 4. 初始化腾讯云 COS 客户端
        config = CosConfig(
            Region=self.region, 
            SecretId=self.secret_id, 
            SecretKey=self.secret_key
        )
        self.client = CosS3Client(config)

    def _generate_key(self, ext: str) -> str:
        """生成存储路径：uploads/年-月/uuid.jpg"""
        date_folder = datetime.now().strftime("%Y-%m")
        return f"uploads/{date_folder}/{uuid.uuid4().hex}.{ext}"

    async def upload_image(self, file_content: bytes, filename: str) -> str:
        """上传并返回带签名的临时 URL"""
        ext = filename.split(".")[-1] if "." in filename else "jpg"
        file_key = self._generate_key(ext)

        # 执行上传
        self.client.put_object(
            Bucket=self.bucket,
            Body=file_content,
            Key=file_key,
            ContentType=f'image/{ext}'
        )

        # 生成 10 分钟有效的预签名 URL
        return self.client.get_presigned_url(
            Method='GET',
            Bucket=self.bucket,
            Key=file_key,
            Expired=600 
        )

# 实例化单例
oss_service = OSSService()