# Task 5
import json
import requests
from datetime import datetime
from pathlib import Path
from hl7apy.core import Message

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
HERMES_BASE_URL = "http://159.203.121.13:8080/v1/snomed/concepts"

TASK1_OUTPUT_FILES = [
    Path(__file__).resolve().parent.parent / "data" / "task1_parent_output.txt",
    Path(__file__).resolve().parent.parent / "src" / "data" / "new_primary_care_patient_id.txt",
]


def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path, encoding="utf-8") as f:
        return json.load(f)["access_token"]


def load_task1_ids():
    ids = {}
    for output_file in TASK1_OUTPUT_FILES:
        if not output_file.exists():
            continue
        with open(output_file) as f:
            for line in f:
                if "=" in line:
                    key, value = line.strip().split("=", 1)
                    ids[key] = value.strip().strip('"').strip("'")
        if ids.get("openemr_patient_id") and ids.get("snomed_concept_id"):
            return ids
    raise FileNotFoundError("Task 1 output not found. Run task1/task1_parent.py first.")


def get_headers():
    return {
        "Accept": "application/fhir+json",
        "Authorization": f"Bearer {load_token()}"
    }


def get_patient(patient_id):
    url = f"{OPENEMR_BASE_URL}/Patient/{patient_id}"
    res = requests.get(url, headers=get_headers(), timeout=30)
    return res.status_code, res.json()


def get_conditions(patient_id):
    url = f"{OPENEMR_BASE_URL}/Condition?patient={patient_id}"
    res = requests.get(url, headers=get_headers(), timeout=30)
    return res.status_code, res.json()


def find_condition_by_snomed(data, snomed_code):
    # match by SNOMED code
    for entry in data.get("entry", []):
        cond = entry.get("resource", {})
        for coding in cond.get("code", {}).get("coding", []):
            if coding.get("code") == snomed_code:
                return cond
    # Fall back to first condition if exact code not found
    entries = data.get("entry", [])
    if entries:
        return entries[0]["resource"]
    return None


def get_extended_snomed(concept_id):
    # fetch SNOMED extended
    url = f"{HERMES_BASE_URL}/{concept_id}/extended"
    res = requests.get(url, timeout=30)
    res.raise_for_status()
    return res.json()


def get_icd_mapping(concept_id, refset_id):
    # ICD-10 mapping
    url = f"{HERMES_BASE_URL}/{concept_id}/map/{refset_id}"
    res = requests.get(url, timeout=30)
    res.raise_for_status()
    mappings = res.json()
    if not mappings:
        return None, None
    m = mappings[0]
    icd_code = m.get("mapTarget", "")
    icd_display = m.get("mapTargetName", "ICD-10 Term")
    return icd_code, icd_display


def get_encounter(patient_id):
    # fetch latest encounter
    url = f"{OPENEMR_BASE_URL}/Encounter?patient={patient_id}&_count=1&_sort=-date"
    res = requests.get(url, headers=get_headers(), timeout=30)
    if res.status_code != 200:
        return None
    entries = res.json().get("entry", [])
    return entries[0]["resource"] if entries else None


def extract_encounter_details(encounter):
    # location, doctor, visit info
    if not encounter:
        return "GeneralClinic", "1", "", "", "", "V001", ""

    # location / room
    locations = encounter.get("location", [])
    if locations:
        loc_display = locations[0].get("location", {}).get("display", "GeneralClinic")
        parts = loc_display.rsplit(" ", 1)
        if len(parts) == 2 and parts[1].isdigit():
            ward = parts[0].replace(" ", "")
            room = parts[1]
        else:
            ward = loc_display.replace(" ", "")
            room = "1"
    else:
        service = encounter.get("serviceType", {}).get("text") or \
                  (encounter.get("type") or [{}])[0].get("text", "GeneralClinic")
        ward = (service or "GeneralClinic").replace(" ", "")
        room = "1"

    # attending doctor
    attending_id, attending_last, attending_first = "", "", ""
    for p in encounter.get("participant", []):
        individual = p.get("individual", {})
        ref = individual.get("reference", "")
        display = individual.get("display", "")
        if ref:
            attending_id = ref.split("/")[-1]
        if display:
            clean = display.replace("Dr. ", "").replace("Dr ", "")
            name_parts = clean.split(" ", 1)
            attending_first = name_parts[0]
            attending_last = name_parts[1] if len(name_parts) > 1 else ""
        break

    # visit number and admit date
    visit_number = encounter.get("id", "V001")
    period = encounter.get("period", {})
    admit_raw = period.get("start", "")
    admit_dt = admit_raw.replace("-", "").replace(":", "").replace("T", "").replace("+", "")[:14] if admit_raw else ""

    return ward, room, attending_id, attending_last, attending_first, visit_number, admit_dt


def automate_icd_lookup(snomed_code):
    # automated ICD mapping
    print(f"  Fetching SNOMED extended data for concept: {snomed_code}")
    extended = get_extended_snomed(snomed_code)
    refsets = extended.get("refsets", [])

    if not refsets:
        raise Exception(f"No SNOMED refsets available for concept {snomed_code} — cannot map to ICD")

    print(f"  Refsets available: {refsets}")
    # use last refset (ICD-10 CM)
    refset_id = refsets[-1]
    print(f"  Using refset: {refset_id}")

    icd_code, icd_display = get_icd_mapping(snomed_code, refset_id)

    if not icd_code:
        raise Exception(f"No ICD mapping found for SNOMED {snomed_code} via refset {refset_id}")

    return icd_code, icd_display


if __name__ == "__main__":
    print("TASK 5 - HL7 v2 ADT MESSAGE\n")

    # load task1 output
    ids = load_task1_ids()
    openemr_patient_id = ids["openemr_patient_id"]
    snomed_code = ids["snomed_concept_id"]
    snomed_term = ids.get("snomed_term", "")
    print("OpenEMR Patient ID:", openemr_patient_id)
    print("SNOMED Concept ID from Task 1:", snomed_code)
    print("SNOMED Term:", snomed_term)

    # fetch patient
    status, patient = get_patient(openemr_patient_id)
    if status != 200:
        print("Failed to fetch patient from OpenEMR, Status:", status)
        exit()

    name = patient["name"][0]
    first = name.get("given", [""])[0]
    last = name.get("family", "")
    birth = patient.get("birthDate", "").replace("-", "")
    gender = "F" if patient.get("gender", "").lower() == "female" else "M"

    address = patient.get("address", [{}])[0]
    street = address.get("line", [""])[0]
    city = address.get("city", "")
    state = address.get("state", "")
    zip_code = address.get("postalCode", "")

    print(f"\nPatient: {first} {last} | DOB: {birth} | Gender: {gender}")

    # fetch conditions
    status, conditions = get_conditions(openemr_patient_id)
    if status != 200:
        print("Failed to fetch conditions from OpenEMR, Status:", status)
        exit()

    condition = find_condition_by_snomed(conditions, snomed_code)
    if not condition:
        print("No condition found in OpenEMR")
        exit()

    condition_text = condition.get("code", {}).get("text") or snomed_term
    print("Condition from OpenEMR:", condition_text)

    # automated ICD mapping
    print("\nAutomated ICD mapping via Hermes:")
    icd_code, icd_desc = automate_icd_lookup(snomed_code)
    print(f"  Mapped ICD code:        {icd_code}")
    print(f"  Mapped ICD description: {icd_desc}")

    # fetch latest encounter for location/room
    print("\nFetching latest encounter from OpenEMR...")
    encounter = get_encounter(openemr_patient_id)
    if encounter:
        print(f"  Encounter ID: {encounter.get('id')}")
        enc_class = encounter.get("class", {}).get("code", "AMB")
        print(f"  Encounter class: {enc_class}")
    else:
        print("  No encounter found, using defaults")
        enc_class = "AMB"

    # map FHIR class code to HL7 patient class
    class_map = {"AMB": "O", "IMP": "I", "EMER": "E", "O": "O", "I": "I", "E": "E"}
    hl7_patient_class = class_map.get(enc_class.upper(), "O")

    ward, room, attending_id, attending_last, attending_first, visit_number, admit_dt = \
        extract_encounter_details(encounter)
    print(f"  Location: {ward} / Room: {room}")
    print(f"  Attending: {attending_first} {attending_last} (ID: {attending_id})")
    print(f"  Visit: {visit_number} | Admit: {admit_dt}")

    # build HL7 message
    msg = Message("ADT_A01")

    # MSH segment
    msg.msh.msh_3 = "OpenEMR"
    msg.msh.msh_4 = "IUHealth"
    msg.msh.msh_5 = "PrimaryCareEHR"
    msg.msh.msh_6 = "IUHealth"
    msg.msh.msh_7 = datetime.now().strftime("%Y%m%d%H%M%S")
    msg.msh.msh_9 = "ADT^A01"
    msg.msh.msh_10 = "MSG00001"
    msg.msh.msh_11 = "P"
    msg.msh.msh_12 = "2.5"

    # PID segment
    msg.pid.pid_1 = "1"
    msg.pid.pid_3 = f"{openemr_patient_id}^^^OpenEMR^MR"
    msg.pid.pid_5 = f"{last}^{first}"
    msg.pid.pid_7 = birth
    msg.pid.pid_8 = gender
    msg.pid.pid_11 = f"{street}^^{city}^{state}^{zip_code}"

    # PV1 segment — visit/location
    msg.pv1.pv1_1 = "1"
    msg.pv1.pv1_2 = hl7_patient_class
    msg.pv1.pv1_3 = f"{ward}^{room}^^^"
    msg.pv1.pv1_4 = "O"                            # admission type: outpatient
    att_id = attending_id or "8"
    att_last = attending_last or "PrimaryCareProvider"
    att_first = attending_first or "General"
    msg.pv1.pv1_7 = f"{att_id}^{att_last}^{att_first}^^^"
    msg.pv1.pv1_10 = "MED"                         # hospital service: medical
    msg.pv1.pv1_14 = "1"                           # admit source: physician referral
    msg.pv1.pv1_18 = "OUT"                         # patient type: outpatient
    msg.pv1.pv1_19 = visit_number
    if admit_dt:
        msg.pv1.pv1_44 = admit_dt

    # DG1 diagnosis
    msg.add_segment("DG1")
    msg.dg1.dg1_1 = "1"
    msg.dg1.dg1_3 = f"{icd_code}^{icd_desc}^ICD-10-CM"
    msg.dg1.dg1_4 = snomed_term        # SNOMED CT preferred term
    msg.dg1.dg1_5 = datetime.now().strftime("%Y%m%d")
    msg.dg1.dg1_6 = "A"

    hl7_text = msg.to_er7()
    # trim trailing pipes from each segment
    hl7_text = "\r".join(
        line.rstrip("|") for line in hl7_text.split("\r") if line.strip()
    ) + "\r"

    # Step 6: Save HL7 message to file in task5 directory
    output = Path(__file__).parent / "adt_message.txt"
    with open(output, "w", encoding="utf-8") as f:
        f.write(hl7_text)

    print(f"\nHL7 message saved to: {output}")
    print("\nHL7 Message:\n")
    print(hl7_text.replace("\r", "\n"))