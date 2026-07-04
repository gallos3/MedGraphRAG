import os
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"

FILES_TO_DOWNLOAD = {
    "moondream2-text-model-f16.gguf": "https://huggingface.co/moondream/moondream2-gguf/resolve/main/moondream2-text-model-f16.gguf",
    "moondream2-mmproj-f16.gguf": "https://huggingface.co/moondream/moondream2-gguf/resolve/main/moondream2-mmproj-f16.gguf"
}

def download_file(url, dest):
    print(f"Downloading {dest.name}...")
    try:
        # User-Agent required by some servers (like HuggingFace) to prevent 403 Forbidden
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response, open(dest, 'wb') as out_file:
            # Simple progress reporting
            file_size = int(response.info().get('Content-Length', -1))
            downloaded = 0
            block_size = 8192
            
            while True:
                buffer = response.read(block_size)
                if not buffer:
                    break
                downloaded += len(buffer)
                out_file.write(buffer)
                
                if file_size > 0:
                    percent = downloaded * 100. / file_size
                    print(f"\rProgress: {percent:.1f}%", end="")
        print(f"\n✅ Successfully downloaded {dest.name}!")
    except Exception as e:
        print(f"\n❌ Error downloading {dest.name}: {e}")

if __name__ == "__main__":
    os.makedirs(MODELS_DIR, exist_ok=True)
    print("Starting VLM models download (Total ~1.5GB). Please wait...")
    
    for filename, url in FILES_TO_DOWNLOAD.items():
        dest_path = MODELS_DIR / filename
        if dest_path.exists():
            print(f"✅ {filename} already exists. Skipping.")
        else:
            download_file(url, dest_path)
    
    print("\n🎉 All models are ready! You can now use the Vision capabilities in MedGraphRAG.")
    input("Press Enter to exit...")
