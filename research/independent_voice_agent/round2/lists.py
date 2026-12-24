"""The tap lists, exactly as the phone page and llm_test/run_modes.py use them. One label per list item."""
LISTS = {
    "chief_complaint": ["Breathing difficulty", "Chest pain", "Abdominal pain", "Vomiting", "Fever", "Stroke signs", "Fall", "Road accident", "Bleeding",
                        "Unconscious or fainted", "Seizure", "Low or high sugar", "Allergic reaction", "Burns", "Pregnancy", "Poisoning or overdose"],
    "symptoms": ["Breathing difficulty", "Chest pain", "Dizzy or fainting", "Sweating", "Vomiting", "Bleeding", "Broken bone", "Swelling",
                 "Weakness on one side", "Slurred speech", "Seizure", "Abdominal pain", "Pain", "Fever", "Headache"],
    "medical_history": ["None known", "Asthma", "Diabetes", "High BP", "Heart disease", "Previous stroke", "Epilepsy", "Kidney disease", "Thyroid", "Pregnant"],
    "allergies": ["None known", "Penicillin", "Sulfa", "Aspirin", "Painkillers"],
    "consciousness": ["Alert and talking", "Confused", "Drowsy, wakes to voice", "Wakes only to a pinch", "No response at all"],
    "interventions": ["Oxygen", "Nebuliser", "IV line", "IV fluids", "Aspirin", "Glucose or dextrose", "Painkiller (tablet or injection)", "Bandage",
                      "Splint", "Neck collar", "CPR", "Adrenaline"],
}
SINGLE = {"chief_complaint", "consciousness"}
LABELS = [f"{field}: {item}" for field, items in LISTS.items() for item in items]
