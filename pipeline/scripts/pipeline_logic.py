import re
import json

def extract_account_info(text, filename, is_onboarding=False):
    # Normalize multiline transcripts into a single line to ensure regex matching
    # isn't prematurely terminated by \n boundaries when using .* operators.
    text = re.sub(r'\s+', ' ', text).strip()
    
    info = {
         "account_id": "UNKNOWN",
         "company_name": "UNKNOWN",
         "office_address": "Unknown",
         "business_hours": {
             "days": "Monday-Friday",
             "start_time": "Unknown",
             "end_time": "Unknown",
             "timezone": "Unknown"
         },
         "services_supported": [],
         "emergency_definition": [],
         "emergency_routing_rules": "Unknown",
         "non_emergency_routing_rules": "Collect details for next business day",
         "call_transfer_rules": {
             "protocol": "Standard transfer protocol",
             "timeout_seconds": 60,
             "fallback": "Apologize and email dispatch"
         },
         "integration_constraints": [],
         "after_hours_flow_summary": "Follow Standard Emergency Flow",
         "office_hours_flow_summary": "Follow Standard Office Hours Flow",
         "questions_or_unknowns": [],
         "notes": []
    }
    
    # ID from filename
    id_match = re.search(r'(ACC\d+)', filename, re.IGNORECASE)
    if id_match:
         info["account_id"] = id_match.group(1).upper()
         
    # Company Name Heuristics Fixes
    name = None
    after_match = re.search(r'(?i:demo call|demo|onboarding call|onboarding|here|calling)\s+(?:with|for)\s+([A-Z][a-zA-Z0-9\s]+?)(?:\.|\s*We\b|\s*The\b|$)', text)
    if after_match:
         name = after_match.group(1).strip()
    else:
         before_match = re.search(r'((?:\S+\s+){1,6})(?i:demo call|demo|onboarding call|onboarding|here|calling)\b', text)
         if before_match:
             name = before_match.group(1).strip()
             prefixes = r'^(?:hello|hi|yes|yeah|okay|so|welcome|to|the|this|is|a|an|for|with|here(?: for)?|i\'m|im)[,\.]?(?:\s+|$)'
             while re.search(prefixes, name, re.IGNORECASE):
                 name = re.sub(prefixes, '', name, flags=re.IGNORECASE).strip()
                 
    if name:
         info["company_name"] = name
    elif not is_onboarding:
         info["questions_or_unknowns"].append("Company name is missing from transcript.")
         
    # Address Heuristics
    if "address is" in text.lower():
        addr_match = re.search(r'address is (.*?\.)', text, re.IGNORECASE)
        if addr_match:
             info["office_address"] = addr_match.group(1).strip()
    elif not is_onboarding:
        info["questions_or_unknowns"].append("Office address not provided.")
    
    # Business Hours
    days_match = re.search(r'(monday\s*(?:through|to|-)\s*friday|mon\s*-\s*fri|weekdays|every\s*day)', text, re.IGNORECASE)
    if days_match:
        info["business_hours"]["days"] = days_match.group(1).title()

    hours_match = re.search(r'(\d{1,2}(?::\d{2})?)\s*(am|pm)?\s*(?:to|-|until|through)\s*(\d{1,2}(?::\d{2})?)\s*(am|pm)?', text, re.IGNORECASE)
    if hours_match:
         st, sampm, et, eampm = hours_match.groups()
         if not sampm and eampm: 
             sampm = "AM" if 7 <= int(st.split(":")[0]) < 12 else "PM"
         if not sampm and not eampm:
             sampm = "AM" if 7 <= int(st.split(":")[0]) < 12 else "PM"
             eampm = "PM" if 1 <= int(et.split(":")[0]) <= 8 else "AM"
             
         sampm = sampm or ""
         eampm = eampm or ""
         
         info["business_hours"]["start_time"] = f"{st} {sampm}".strip().upper()
         info["business_hours"]["end_time"] = f"{et} {eampm}".strip().upper()
    
    tz_match = re.search(r'\b(EST|PST|CST|MST|Central Time|Eastern Time|Mountain Time|Pacific Time)\b', text, re.IGNORECASE)
    if tz_match:
         tz_str = tz_match.group(1).upper()
         tz_map = {"CENTRAL TIME": "CST", "EASTERN TIME": "EST", "MOUNTAIN TIME": "MST", "PACIFIC TIME": "PST"}
         info["business_hours"]["timezone"] = tz_map.get(tz_str, tz_str)
    elif not is_onboarding:
         info["questions_or_unknowns"].append("Timezone not explicitly stated.")
              
    # Emergencies (Safe Extraction with Negation Checks)
    negation_pattern = r"(?:not|isn't|wasn't|aren't|weren't)[^.]*?(?:emergency|emergencies)"
    clean_text = re.sub(negation_pattern, "", text, flags=re.IGNORECASE)
    
    m1 = re.findall(r'([a-zA-Z\s]+?)\s+is an emergency', clean_text, re.IGNORECASE)
    m2 = re.findall(r'consider\s+([a-zA-Z\s]+?)\s+(?:an\s+)?emergenc(?:y|ies)', clean_text, re.IGNORECASE)
    m3 = re.findall(r'emergencies include\s+([a-zA-Z\s,]+)(?:\.|and|$)', clean_text, re.IGNORECASE)
    
    general_pattern = r'(pipe burst|sewage backup|alarm won\'t turn off|system breached|sparking hazards|total power loss|AC down.*?freezer|heating failure|no heat below freezing|fire|leak|urgent calls|power outages|power outage|total heating failure below freezing)'
    m4 = re.findall(general_pattern, clean_text, re.IGNORECASE)
    
    found_emergencies = []
    for m in (m1 + m2 + m3 + m4):
         val = m.strip()
         if val and len(val.split()) <= 8:
              found_emergencies.append(val)
              
    if found_emergencies:
         info["emergency_definition"].extend(found_emergencies)
    elif not is_onboarding:
         info["questions_or_unknowns"].append("Emergency definitions are vague.")
              
    # Transfers & Routing
    t_match = re.search(r"if( a)? transfer fails(.*?)(apologize.*?dispatch|tell them.*?mins|callback|within \d+ hours|email dispatch)", text, re.IGNORECASE)
    if t_match:
         info["call_transfer_rules"]["fallback"] = t_match.group(3).strip()
    else:
         fallback = re.search(r'fails.*?(\w+.*)', text, re.IGNORECASE)
         if fallback:
             info["call_transfer_rules"]["fallback"] = fallback.group(1)[:40]
             
    time_match = re.search(r'fails after (\d+) seconds', text, re.IGNORECASE)
    if time_match:
         info["call_transfer_rules"]["timeout_seconds"] = int(time_match.group(1))
              
    int_match = re.findall(r'(never create.*?servicetrade|do not make.*?servicetrade)', text, re.IGNORECASE)
    if int_match:
         info["integration_constraints"].extend([m.strip() for m in int_match])
              
    route_match = re.search(r'(?:route|transfer|send|forward|go to|should go to|dispatch to).{0,40}?(?:to\s+)?(?:our\s+|the\s+)?(dispatch|phone tree|Bob|on-call tech(?:nician)?|technician|master plumber|roster|on-call number|nighttime tech(?:nician)?|night tech(?:nician)?|automated phone tree)', text, re.IGNORECASE)
    if route_match:
         info["emergency_routing_rules"] = route_match.group(1).strip()
         
    non_route = re.search(r'(?:non-emergenc(?:y|ies)|schedule non-emergency work|collect details).*?(wait till next day|during office hours|for next business day|wait until tomorrow|wait for office hours)', text, re.IGNORECASE)
    if non_route:
         info["non_emergency_routing_rules"] = non_route.group(0).strip()
         
    service_match = re.search(r'we (?:do|provide|support) (.*?)(?:company|\.|and)', text, re.IGNORECASE)
    if service_match:
         info["services_supported"] = [s.strip() for s in service_match.group(1).split("and") if s.strip()]
         
    common_services = ["AC and heating maintenance", "residential plumbing", "drain cleaning", "fire alarm systems", "sprinkler repair"]
    for c_service in common_services:
         if c_service.lower() in text.lower() and c_service not in info["services_supported"]:
              info["services_supported"].append(c_service)

    # Array Deduplication
    info["services_supported"] = list(dict.fromkeys(info["services_supported"]))
    info["emergency_definition"] = list(dict.fromkeys(info["emergency_definition"]))
    info["integration_constraints"] = list(dict.fromkeys(info["integration_constraints"]))
    info["questions_or_unknowns"] = list(dict.fromkeys(info["questions_or_unknowns"]))

    return info

def generate_agent_spec(memo, version):
    v_hours = f"{memo['business_hours']['start_time']} to {memo['business_hours']['end_time']} {memo['business_hours']['timezone']}"
    
    # We turn the system prompt into a JSON array of strings so that it renders beautifully on multiple lines
    # rather than rendering as a single massive string filled with "\n" escape characters.
    system_prompt_lines = [
        f"You are Clara, an AI assistant for {memo['company_name']}.",
        f"Business Hours: {v_hours}.",
        "",
        "RULES:",
        "- Do not mention internal tools or functions to the caller.",
        "- Be polite and professional.",
        "",
        "[BUSINESS HOURS FLOW]",
        f"- Greeting: \"Hello, thank you for calling {memo['company_name']}.\"",
        "- Ask purpose of the call.",
        "- Collect Name and Phone Number.",
        "- Use `transfer_call` tool to route to the office. ",
        f"- If `transfer_call` fails: {memo['call_transfer_rules']['fallback']}.",
        "- Ask \"Is there anything else I can help you with today?\". Close politely if no.",
        "",
        "[AFTER HOURS FLOW]",
        f"- Greeting: \"Thank you for calling {memo['company_name']}. We are currently after hours.\"",
        "- Ask purpose of the call.",
        f"- Confirm Emergency. Emergency triggers are strict: {', '.join(memo['emergency_definition'])}.",
        "- If Emergency: immediately collect Name, Phone Number, and Service/Dispatch Address. ",
        f"- Use `transfer_call` tool to route Emergency to: {memo['emergency_routing_rules']}.",
        f"- If transfer fails: {memo['call_transfer_rules']['fallback']}.",
        f"- If Non-Emergency: {memo['non_emergency_routing_rules']}. Confirm follow-up during regular business hours.",
        "- Ask \"Is there anything else?\". Close politely.",
        "",
        "Integration Constraints:",
        f"- {', '.join(memo['integration_constraints']) if memo['integration_constraints'] else 'None applicable.'}"
    ]
    
    spec = {
         "llm_websocket_url": f"wss://api.example.com/stream/{memo['account_id']}",
         "agent_name": f"{memo['company_name'].replace(' ', '')}_v{version}",
         "voice_id": "11labs-charlie-professional",
         "fallback_voice_ids": ["11labs-sarah-professional"],
         "system_prompt": system_prompt_lines,
         "key_variables": {
             "timezone": memo['business_hours']['timezone'],
             "business_hours": v_hours,
             "office_address": memo['office_address'],
             "emergency_routing": memo['emergency_routing_rules']
         },
         "call_transfer_protocol": memo['call_transfer_rules']['protocol'],
         "fallback_protocol": memo['call_transfer_rules']['fallback'],
         "tools": [
              {
                   "name": "transfer_call",
                   "description": "Transfers the call to a human agent.",
                   "config": {
                       "timeout_ms": memo['call_transfer_rules']['timeout_seconds'] * 1000
                   }
              }
         ],
         "metadata": {
              "version": f"v{version}",
              "company_name": memo['company_name']
         }
    }
    return spec
