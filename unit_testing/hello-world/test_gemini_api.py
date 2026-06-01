from google import genai
import os

# पर्यावरण चर से API key पढ़ें
api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    raise ValueError("GEMINI_API_KEY पर्यावरण चर सेट नहीं है")

client = genai.Client(api_key=api_key)

# gemini-2.5-flash नया मॉडल है, नए उपयोगकर्ताओं के लिए उपलब्ध है
response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents="Say 'Hello World! Gemini API is working.' and nothing else."
)

print("✅ Gemini API Key is working!")
print("Response:", response.text)
