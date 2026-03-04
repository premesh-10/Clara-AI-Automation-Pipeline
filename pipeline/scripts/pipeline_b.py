import os
import glob
import json
import logging
from pipeline_logic import extract_account_info, generate_agent_spec

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def merge_arrays(old_arr, new_arr, label, changes_list):
    old_set = set(old_arr)
    new_set = set(new_arr)
    
    added = new_set - old_set
    # Removed would only happen if clients explicitly requested removing something,
    # but based on heuristics we usually just find triggers.
    
    if added:
        changes_list.append(f"[{label}] added entries: {list(added)}")
        
    merged = list(old_set.union(new_set))
    return merged

def update_memo(old_memo, new_extracted):
    updated = old_memo.copy()
    changes = []
    
    for k, v in new_extracted.items():
        if k in ["account_id", "company_name"]:
             continue
             
        # Merge lists
        if isinstance(v, list):
             if new_extracted[k]:
                  old_list = old_memo.get(k, [])
                  # Only unknowns array has subtraction semantics
                  if k == "questions_or_unknowns":
                       pass # handled separately below  
                  else:
                       updated[k] = merge_arrays(old_list, v, k, changes)
             continue
             
        # Dictionaries (like business_hours)
        if isinstance(v, dict):
             if updated.get(k) != v:
                  for sub_k, sub_v in v.items():
                       if sub_v and sub_v != "Unknown" and old_memo.get(k, {}).get(sub_k) != sub_v:
                            changes.append(f"[{k}.{sub_k}] changed from '{old_memo.get(k, {}).get(sub_k)}' to '{sub_v}'.")
                            updated[k][sub_k] = sub_v
             continue
             
        # Primitives
        if v and v != "Unknown" and v != "None":
             if updated.get(k) != v:
                 changes.append(f"[{k}] changed from '{updated.get(k)}' to '{v}'.")
                 updated[k] = v
                 
    # Questions Resolution Logic
    if old_memo.get("questions_or_unknowns"):
         resolved = []
         for q in old_memo["questions_or_unknowns"]:
              # Simple heuristic resolution based on missing fields that got filled
              if "Timezone" in q and updated["business_hours"]["timezone"] != "Unknown":
                   resolved.append(q)
                   changes.append(f"[questions_or_unknowns] resolved: '{q}'")
              elif "Emergency definitions" in q and len(updated["emergency_definition"]) > len(old_memo.get("emergency_definition", [])):
                   resolved.append(q)
                   changes.append(f"[questions_or_unknowns] resolved: '{q}'")
              elif "Office address" in q and updated["office_address"] != "Unknown":
                   resolved.append(q)
                   changes.append(f"[questions_or_unknowns] resolved: '{q}'")
                   
         updated["questions_or_unknowns"] = [q for q in old_memo["questions_or_unknowns"] if q not in resolved]
                 
    return updated, changes

def process_onboarding_calls():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(script_dir, "..", "data", "onboarding_calls")
    output_dir = os.path.join(script_dir, "..", "outputs", "accounts")
    
    files = glob.glob(os.path.join(data_dir, "*.txt"))
    for file in files:
        with open(file, "r") as f:
            text = f.read().strip()
            
        if not text:
             logging.error(f"[{file}] Transcript is empty! Aborting updates.")
             continue
            
        new_extracted = extract_account_info(text, file, is_onboarding=True)
        account_id = new_extracted["account_id"]
        
        v1_memo_path = os.path.join(output_dir, account_id, "v1", "account_memo.json")
        if not os.path.exists(v1_memo_path):
             logging.error(f"[{account_id}] No v1 found. Skip patching.")
             continue
             
        with open(v1_memo_path, "r") as f:
             old_memo = json.load(f)
             
        updated_memo, changes = update_memo(old_memo, new_extracted)
        
        # Prevent identical override loops
        if not changes:
             logging.info(f"[{account_id}] No changes mapped from onboarding. Skipping v2.")
             continue
        
        v2_dir = os.path.join(output_dir, account_id, "v2")
        os.makedirs(v2_dir, exist_ok=True)
        
        spec = generate_agent_spec(updated_memo, "2")
        
        memo_tmp = os.path.join(v2_dir, "account_memo.tmp.json")
        spec_tmp = os.path.join(v2_dir, "agent_spec.tmp.json")
        chg_tmp = os.path.join(output_dir, account_id, "changelog.tmp.md")
        
        with open(memo_tmp, "w") as f:
             json.dump(updated_memo, f, indent=4)
        with open(spec_tmp, "w") as f:
             json.dump(spec, f, indent=4)
             
        os.replace(memo_tmp, os.path.join(v2_dir, "account_memo.json"))
        os.replace(spec_tmp, os.path.join(v2_dir, "agent_spec.json"))
             
        changelog_path = os.path.join(output_dir, account_id, "changelog.md")
        with open(chg_tmp, "w") as f:
             f.write(f"# Changelog for {account_id}\n\n## v1->v2 Updates\n")
             for c in changes:
                 f.write(f"- {c}\n")
        
        os.replace(chg_tmp, changelog_path)
                 
        logging.info(f"[{account_id}] v2 generated and changelog updated safely.")

if __name__ == "__main__":
    process_onboarding_calls()
