import json
import requests
from pathlib import Path
from hl7apy.core import Message

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
OPENEMR_PATIENT_ID = "9d0432ce-07ad-42c4-953b-e448fd17d685"


def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path, encoding="utf-8") as f:
        return json.load(f)["access_token"]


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


def find_condition(data):
    for entry in data.get("entry", []):
        cond = entry.get("resource", {})
        if cond.get("code", {}).get("text") == "Essential Hypertension":
            return cond
    return None


def map_to_icd(condition_text):
    text = condition_text.lower()

    if "hypertension" in text:
        return "I10", "Essential hypertension"
    elif "diabetes" in text:
        return "E11.9", "Type 2 diabetes mellitus without complications"
    else:
        return "R69", condition_text


if __name__ == "__main__":

    print("TASK 5 - HL7 MESSAGE\n")

    # Step 1: Getting patient
    status, patient = get_patient(OPENEMR_PATIENT_ID)

    name = patient["name"][0]
    first = name["given"][0]
    last = name["family"]
    birth = patient["birthDate"].replace("-", "")
    gender = "F" if patient["gender"] == "female" else "M"

    address = patient["address"][0]
    street = address["line"][0]
    city = address["city"]
    state = address["state"]
    zip_code = address["postalCode"]

    # Step 2: Getting condition
    status, conditions = get_conditions(OPENEMR_PATIENT_ID)
    condition = find_condition(conditions)

    condition_text = condition["code"]["text"]

    print("Condition from OpenEMR:", condition_text)

    # Step 3: Automated ICD mapping
    icd_code, icd_desc = map_to_icd(condition_text)

    # Adding prints for ICD automation
    print("Mapped ICD code:", icd_code)
    print("Mapped ICD description:", icd_desc)
    print()

    # Step 4: Building HL7 message
    msg = Message("ADT_A01")

    # MSH
    msg.msh.msh_3 = "OpenEMR"
    msg.msh.msh_4 = "IUHealth"
    msg.msh.msh_5 = "PrimaryCareEHR"
    msg.msh.msh_6 = "IUHealth"
    msg.msh.msh_7 = "20260415183000"
    msg.msh.msh_9 = "ADT^A01"
    msg.msh.msh_10 = "MSG00001"
    msg.msh.msh_11 = "P"
    msg.msh.msh_12 = "2.5"

    # PID
    msg.pid.pid_1 = "1"
    msg.pid.pid_3 = f"{OPENEMR_PATIENT_ID}^^^OpenEMR^MR"
    msg.pid.pid_5 = f"{last}^{first}"
    msg.pid.pid_7 = birth
    msg.pid.pid_8 = gender
    msg.pid.pid_11 = f"{street}^^{city}^{state}^{zip_code}"

    # PV1
    msg.pv1.pv1_1 = "1"
    msg.pv1.pv1_2 = "O"

    # DG1
    msg.add_segment("DG1")
    msg.dg1.dg1_1 = "1"
    msg.dg1.dg1_3 = f"{icd_code}^{icd_desc}^ICD-10-CM"
    msg.dg1.dg1_5 = "20260415"
    msg.dg1.dg1_6 = "A"

    hl7_text = msg.to_er7()

    # Step 5: Save file
    output = Path(__file__).parent / "data" / "emma_smith_adt_message.txt"
    output.parent.mkdir(exist_ok=True)

    with open(output, "w") as f:
        f.write(hl7_text)

    print("Saved to:", output)
    print("\nHL7 Message:\n")
    print(hl7_text.replace("\r", "\n"))