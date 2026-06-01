import anthropic
import os

# 把你的 API key 填在这里，或者设置环境变量 ANTHROPIC_API_KEY
# os.environ["ANTHROPIC_API_KEY"] = "sk-ant-api03-..."

client = anthropic.Anthropic()  # 自动读取环境变量 ANTHROPIC_API_KEY

message = client.messages.create(
    model="claude-haiku-4-5-20251001",  # 用最便宜的模型测试，省 credits
    max_tokens=64,
    messages=[
        {"role": "user", "content": "Say 'Hello World! API is working.' and nothing else."}
    ]
)

print("✅ API Key is working!")
print("Response:", message.content[0].text)
print(f"Tokens used — input: {message.usage.input_tokens}, output: {message.usage.output_tokens}")
