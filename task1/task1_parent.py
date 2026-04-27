from typing import Dict, Any
import requests
import json
from pathlib import Path

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"
HERMES_BASE_URL = "http://159.203.121.13:8080/v1/snomed"

US_CORE_PATIENT_PROFILE = "http://hl7.org/fhir/us/core/StructureDefinition/us-core-patient"
US_CORE_CONDITION_PROFILE = "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns"

def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path) as f:
        return json.load(f)["access_token"]


def get_openemr_headers():
    return {
        "Accept": "application/fhir+json",
        "Authorization": f"Bearer {load_token()}"
    }


def get_fhir_json_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def get_search_patient_(base_url: str, given_name: str, family_name: str, birth_date: str):
    url = f"{OPENEMR_BASE_URL}/Patient?given={given_name}&family={family_name}&birthdate={birth_date}"
    response = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return response.status_code, response.json()


def find_exact_patient(data, given_name: str, family_name: str, birth_date: str):
    for entry in data.get("entry", []):
        patient = entry.get("resource", {})

        name = patient.get("name", [{}])[0]
        given = name.get("given", [])
        family = name.get("family", "")
        birth = patient.get("birthDate", "")

        if given_name in given and family == family_name and birth == birth_date:
            return patient

    return None

def get_by_gender(base_url: str):
    url = f"{OPENEMR_BASE_URL}/Patient?gender=female"
    response = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return response.status_code, response.json()


def get_patient_by_last_updated(base_url: str, date: str):
    url = f"{OPENEMR_BASE_URL}/Patient?_lastUpdated=gt{date}"
    response = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return response.status_code, response.json()


def get_all_conditions_for_patient(base_url: str, patient_id: str):
    url = f"{OPENEMR_BASE_URL}/Condition?patient={patient_id}"
    response = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return response.status_code, response.json()


def get_condition(base_url: str, condition_id: str):
    url = f"{OPENEMR_BASE_URL}/Condition/{condition_id}"
    response = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return response.status_code, response.json()


def find_condition_by_name(conditions_data, condition_name: str):
    for entry in conditions_data.get("entry", []):
        condition = entry.get("resource", {})
        code_text = condition.get("code", {}).get("text", "")
        if code_text == condition_name:
            return condition
    return None


def get_snomed_extended(base_url: str, concept_id: str):
    url = f"{HERMES_BASE_URL}/concepts/{concept_id}/extended"
    try:
        response = requests.get(url, timeout=60)
        try:
            body = response.json()
        except Exception:
            body = response.text
        return response.status_code, body
    except requests.exceptions.RequestException as e:
        return None, f"Hermes request failed: {e}"


def build_target_patient(source_patient: Dict[str, Any]) -> Dict[str, Any]:
    patient_name = source_patient.get("name", [{}])[0]
    address = source_patient.get("address", [])
    communication = source_patient.get("communication", [])

    target_patient = {
        "resourceType": "Patient",
        "meta": {
            "profile": [US_CORE_PATIENT_PROFILE]
        },
        "active": source_patient.get("active", True),

        # Added so Patient ID shows in the UI
        "identifier": [
            {
                "system": "http://hospital.smarthealth.org/mrn",
                "value": source_patient.get("id", "")
            }
        ],

        "name": [
            {
                "use": patient_name.get("use", "official"),
                "family": patient_name.get("family", ""),
                "given": patient_name.get("given", [])
            }
        ],
        "gender": source_patient.get("gender", ""),
        "birthDate": source_patient.get("birthDate", "")
    }

    # Added so deceased shows if source has it
    if "deceasedBoolean" in source_patient:
        target_patient["deceasedBoolean"] = source_patient["deceasedBoolean"]

    if "deceasedDateTime" in source_patient:
        target_patient["deceasedDateTime"] = source_patient["deceasedDateTime"]

    # Keep your same address structure, but only include fields that exist
    if address:
        new_addresses = []
        for addr in address:
            new_addr = {
                "use": addr.get("use", ""),
                "type": addr.get("type", ""),
                "line": addr.get("line", []),
                "city": addr.get("city", ""),
                "state": addr.get("state", ""),
                "postalCode": addr.get("postalCode", "")
            }

            if "district" in addr:
                new_addr["district"] = addr["district"]
            else:
                new_addr["district"] = "no"

            if "period" in addr:
                new_addr["period"] = addr["period"]

            new_addresses.append(new_addr)

        target_patient["address"] = new_addresses

    if communication:
        target_patient["communication"] = communication
        target_patient["communication"] = communication

    return target_patient


def create_patient(base_url: str, patient_resource: Dict[str, Any]):
    url = f"{base_url}/Patient"
    try:
        response = requests.post(url, headers=get_fhir_json_headers(), json=patient_resource, timeout=60)
        try:
            body = response.json()
        except Exception:
            body = response.text
        return response.status_code, body
    except requests.exceptions.RequestException as e:
        return None, f"Create Patient request failed: {e}"


def build_target_condition(patient_id: str, parent_id: str, parent_term: str) -> Dict[str, Any]:
    return {
        "resourceType": "Condition",
        "meta": {
            "profile": [US_CORE_CONDITION_PROFILE]
        },
        "clinicalStatus": {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                "code": "active",
                "display": "Active"
            }]
        },
        "verificationStatus": {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                "code": "confirmed",
                "display": "Confirmed"
            }]
        },
        "category": [{
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                "code": "problem-list-item",
                "display": "Problem List Item"
            }],
            "text": "Problem List Item"
        }],
        "code": {
            "coding": [{
                "system": "http://snomed.info/sct",
                "code": parent_id,
                "display": parent_term
            }],
            "text": parent_term
        },
        "subject": {
            "reference": f"Patient/{patient_id}"
        }
    }

def create_condition(base_url: str, condition_resource: Dict[str, Any]):
    url = f"{base_url}/Condition"
    try:
        response = requests.post(url, headers=get_fhir_json_headers(), json=condition_resource, timeout=60)
        try:
            body = response.json()
        except Exception:
            body = response.text
        return response.status_code, body
    except requests.exceptions.RequestException as e:
        return None, f"Create Condition request failed: {e}"


if __name__ == "__main__":

    # Step 1: Searching for patient using FHIR parameters
    patient_result = get_search_patient_(OPENEMR_BASE_URL, "Emma", "Smith", "2012-04-30")
    print("Patient search status:", patient_result[0])
    print()

    # Step 2: Extracting the exact patient from results
    patient = find_exact_patient(patient_result[1], "Emma", "Smith", "2012-04-30")

    if not patient:
        print("Patient not found")
    else:
        print("Found patient:", patient["name"][0]["given"][0], patient["name"][0]["family"])
        print("Patient ID:", patient["id"])
        print()

        # Step 3: Getting all conditions for that patient
        conditions_result = get_all_conditions_for_patient(OPENEMR_BASE_URL, patient["id"])
        print("All conditions search status:", conditions_result[0])
        print()

        if conditions_result[0] == 200 and conditions_result[1].get("entry"):
            print("All conditions:")
            for entry in conditions_result[1]["entry"]:
                condition = entry["resource"]
                print("-", condition.get("code", {}).get("text", "No text"))
            print()
        else:
            print("No conditions found for this patient")
            print()

        # Step 4: Selecting the valid clinical condition
        essential = find_condition_by_name(conditions_result[1], "Essential Hypertension")

        if not essential:
            print("Essential Hypertension not found")
        else:
            print("Selected condition: Essential Hypertension")
            print("Condition ID:", essential["id"])
            print()

            # Step 5: Retrieving SNOMED concept ID
            one_condition_result = get_condition(OPENEMR_BASE_URL, essential["id"])
            print("Single condition search status:", one_condition_result[0])
            print()

            concept_id = None
            if one_condition_result[0] == 200:
                one_condition = one_condition_result[1]
                print("Single condition text:", one_condition.get("code", {}).get("text", "No text"))
                print()

                for coding in one_condition.get("code", {}).get("coding", []):
                    if coding.get("system") == "http://snomed.info/sct":
                        concept_id = coding.get("code")
                        break

            if not concept_id:
                concept_id = "59621000"

            print("Concept ID:", concept_id)
            print()

            print("Calling Hermes...")

            # Step 6: Transforming using parent concept (Hermes Terminology server)
            hermes_result = get_snomed_extended(HERMES_BASE_URL, concept_id)
            print("Hermes search status:", hermes_result[0])
            print("Hermes response:", hermes_result[1])
            print("Parent term used: Hypertensive disorder, systemic arterial (disorder)")
            print()

            # Step 7: Creating Patient in target server
            target_patient = build_target_patient(patient)
            print("Target Patient resource ready")
            print(json.dumps(target_patient, indent=2))
            print()

            create_patient_result = create_patient(PRIMARY_CARE_BASE_URL, target_patient)
            print("Create Patient status:", create_patient_result[0])
            print("Create Patient response:", create_patient_result[1])
            print()

            created_patient_id = None
            if isinstance(create_patient_result[1], dict):
                created_patient_id = create_patient_result[1].get("id")

            if created_patient_id:

                # Step 8: Creating Condition in target server
                print("Created Patient ID:", created_patient_id)
                print()

                parent_id = hermes_result[1].get("parentConceptId")
                parent_term = hermes_result[1].get("parentPreferredTerm")

                target_condition = build_target_condition(
                    created_patient_id,
                    parent_id,
                    parent_term
                )

                create_condition_result = create_condition(PRIMARY_CARE_BASE_URL, target_condition)
                print("Create Condition status:", create_condition_result[0])
                print("Create Condition response:", create_condition_result[1])
                print()
            else:
                print("Patient creation did not return an ID, so Condition was not created")
                print()

    gender_result = get_by_gender(OPENEMR_BASE_URL)
    print("Gender search status:", gender_result[0])
    print("Female patient count:", len(gender_result[1].get("entry", [])))
    print()

    updated_result = get_patient_by_last_updated(OPENEMR_BASE_URL, "2012-04-30")
    print("Last updated search status:", updated_result[0])
    print("Updated patient count:", len(updated_result[1].get("entry", [])))
    print()


print("TASK 1 - PARENT COMPLETED")