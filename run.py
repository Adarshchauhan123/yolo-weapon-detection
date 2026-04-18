import os
import sys
import uvicorn
from dotenv import load_dotenv

# Provide a helper script to run the application easily
def main():
    load_dotenv()
    
    # Optional: Log the device configuration if you are passing CUDA_VISIBLE_DEVICES
    if "CUDA_VISIBLE_DEVICES" in os.environ:
        print(f"[*] Limiting GPU access to CUDA_VISIBLE_DEVICES={os.environ['CUDA_VISIBLE_DEVICES']}")
        
    print("[*] Starting FastAPI Web Server...")
    print("[*] Access the dashboard at: http://localhost:8000")
    
    # Run Uvicorn server (points to main.py -> app)
    # Using import string "backend.main:app" requires that the directory structure is reachable
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=False)

if __name__ == "__main__":
    main()
