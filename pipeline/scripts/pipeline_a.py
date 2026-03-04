import sys
import os
import glob
import json
import logging
from pipeline_logic import extract_account_info, generate_agent_spec

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def process_demo_calls(force=False):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(script_dir, "..", "data", "demo_calls")
    output_dir = os.path.join(script_dir, "..", "outputs", "accounts")
    
    files = glob.glob(os.path.join(data_dir, "*.txt"))
    for file in files:
        with open(file, "r") as f:
            text = f.read().strip()
            
        if not text:
             logging.error(f"[{file}] Transcript is empty! Aborting generation.")
             continue
            
        memo = extract_account_info(text, file, is_onboarding=False)
        account_id = memo["account_id"]
        if account_id == "UNKNOWN":
             logging.warning(f"Skipping {file} (No account_id)")
             continue
             
        v1_dir = os.path.join(output_dir, account_id, "v1")
        if os.path.exists(v1_dir) and not force:
             logging.info(f"[{account_id}] v1 already exists. Use --force to overwrite. Skipping.")
             continue
             
        os.makedirs(v1_dir, exist_ok=True)
        
        if memo["company_name"] == "UNKNOWN":
             logging.error(f"[{account_id}] Company name missing! Flagging required review.")
             memo["questions_or_unknowns"].append("CRITICAL: Company Name not identified.")
             # We skip agent spec generation as it relies on company name interpolations.
             with open(os.path.join(v1_dir, "account_memo.json"), "w") as f:
                 json.dump(memo, f, indent=4)
             continue
             
        spec = generate_agent_spec(memo, "1")
        
        # Atomic Writes
        memo_tmp = os.path.join(v1_dir, "account_memo.tmp.json")
        spec_tmp = os.path.join(v1_dir, "agent_spec.tmp.json")
        
        with open(memo_tmp, "w") as f:
             json.dump(memo, f, indent=4)
        with open(spec_tmp, "w") as f:
             json.dump(spec, f, indent=4)
             
        os.replace(memo_tmp, os.path.join(v1_dir, "account_memo.json"))
        os.replace(spec_tmp, os.path.join(v1_dir, "agent_spec.json"))
             
        logging.info(f"[{account_id}] v1 generated successfully.")

if __name__ == "__main__":
    force_run = "--force" in sys.argv
    process_demo_calls(force=force_run)
