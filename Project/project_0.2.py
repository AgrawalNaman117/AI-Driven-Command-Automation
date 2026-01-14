import subprocess
import sys
import os
import json
import re
import platform
import ctypes
import time

# === Detect platform and load prompt ===
OS_TYPE = platform.system()

def load_prompt():
    script_dir = os.path.dirname(os.path.abspath(__file__))  # directory of this script
    prompt_dir = os.path.join(script_dir, "prompts")         # absolute path

    if OS_TYPE == "Windows":
        path = os.path.join(prompt_dir, "windows_prompt.txt")
    elif OS_TYPE == "Linux":
        path = os.path.join(prompt_dir, "linux_prompt.txt")
    else:
        return "You are a Unix-like system assistant. Follow Linux-style automation conventions."

    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        print(f"Error: prompt file not found at {path}")
        return ""
    except Exception as e:
        print(f"Error reading prompt file: {e}")
        return ""

os_prompt = load_prompt()

# === Ensure required package ===
def ensure_package(package_name):
    try:
        __import__(package_name)
    except ImportError:
        print(f"Installing {package_name}...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", package_name])
        print(f"{package_name} installed successfully.")

ensure_package("google-generativeai")
import google.generativeai as genai

# === Configure Gemini API ===
genai.configure(api_key="")
model = genai.GenerativeModel("")

# === Admin privilege enforcement ===
def ensure_admin():
    if OS_TYPE != "Windows":
        return
    try:
        if not ctypes.windll.shell32.IsUserAnAdmin():
            print("Restarting with administrator privileges...")
            params = " ".join(sys.argv)
            ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
            sys.exit(0)
    except Exception as e:
        print(f"Admin privilege check failed: {e}")

# === Load chat history ===
def load_chat_history(path="chat_history.json", limit=10):
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError:
        return ""
    history = data[-limit:]
    formatted = ""
    for pair in history:
        formatted += f"User: {pair['user']}\nAssistant: {pair['bot']}\n"
    return formatted.strip()

# === Generate system code using Gemini ===
def generate_commands(user_input, model, chat_history=""):
    enhanced_prompt = f"""
{os_prompt}

Previous chat context (if relevant):
{chat_history}

User request:
{user_input}

Output only clean Python code that fulfills this request. Do not include markdown, emojis, or extra text.
The code should be directly runnable using Python on {OS_TYPE}.
"""
    response = model.generate_content(enhanced_prompt)
    return response.text if response and response.text else ""

# === Detect if admin privileges are required ===
def check_admin_required(user_input):
    admin_keywords = [
        "dns", "firewall", "ipconfig", "netsh",
        "adapter", "proxy", "system", "registry",
        "administrator", "service", "driver"
    ]
    return any(word in user_input.lower() for word in admin_keywords)

# === Run generated Python code ===
def run_code(code_text, requires_admin=False):
    cleaned_code = code_text.strip()
    cleaned_code = re.sub(r"```+[\w]*", "", cleaned_code).strip()

    if not cleaned_code:
        print("No valid code was generated.")
        return "No valid code to execute."

    if requires_admin and OS_TYPE == "Windows":
        ensure_admin()

    output_file = "output.py"
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(cleaned_code)

    print("\noutput.py created. Executing...\n")

    try:
        completed = subprocess.run(
            [sys.executable, output_file],
            capture_output=True,
            text=True
        )
        print("=== Output ===")
        print(completed.stdout)
        if completed.stderr.strip():
            print("=== Errors ===")
            print(completed.stderr)
    except subprocess.CalledProcessError as e:
        print(f"Execution error: {e}")
    except Exception as e:
        print(f"Unexpected runtime error: {e}")
    finally:
        os.remove(output_file)
        print("output.py has been deleted after execution.\n")

    return extract_final_print(cleaned_code)

# === Extract last print() message ===
def extract_final_print(code_text):
    matches = re.findall(r'print\((?:f|F)?[\'"](.*?)[\'"]\)', code_text)
    return matches[-1] if matches else "Task completed."

# === Log chat interaction ===
def log_chat_json(user_input, bot_response, generated_code):
    history_file = "chat_history.json"
    if os.path.exists(history_file):
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError:
            data = []
    else:
        data = []

    data.append({
        "user": user_input.strip(),
        "bot": bot_response.strip(),
        "code": generated_code.strip()
    })

    with open(history_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

# === Main Function ===
def main():
    print(f"System Assistant running on {OS_TYPE} (type 'exit' to quit)\n")
    ensure_admin()

    while True:
        user_input = input("Enter your request: ").strip()
        if user_input.lower() in ["exit", "quit"]:
            print("Exiting. Goodbye.")
            break

        chat_history = load_chat_history()
        requires_admin = check_admin_required(user_input)

        print("\nGenerating executable code...\n")
        generated_text = generate_commands(user_input, model, chat_history)
        if not generated_text:
            print("No code generated. Try again with a more specific request.")
            continue

        print("Running generated code...\n")
        final_response = run_code(generated_text, requires_admin)
        log_chat_json(user_input, final_response, generated_text)

# === Entry Point ===
if __name__ == "__main__":
    main()
