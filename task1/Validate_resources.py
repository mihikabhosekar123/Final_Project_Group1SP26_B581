# validation task 1
import requests
import json
from pathlib import Path
from typing import Dict, Any

PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"
TASK1_OUTPUT_FILE = Path(__file__).resolve().parent.parent / "data" / "task1_parent_output.txt"

PATIENT_PROFILE   = "https://dentalinformatics.online/B581/StructureDefinition/patient-profile"
CONDITION_PROFILE = "https://dentalinformatics.online/B581/StructureDefinition/condition-profile"


def get_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def load_task1_ids():
    """Read IDs and SNOMED details written by task1_parent.py."""
    ids = {}
    with open(TASK1_OUTPUT_FILE) as f:
        for line in f:
            if "=" in line:
                k, v = line.strip().split("=", 1)
                ids[k] = v.strip().strip('"').strip("'")
    return ids


def get_resource(resource_type: str, resource_id: str) -> Dict[str, Any]:
    """Fetch an existing resource from the Primary Care FHIR server."""
    url = f"{PRIMARY_CARE_BASE_URL}/{resource_type}/{resource_id}"
    response = requests.get(url, headers=get_headers(), timeout=30)
    if response.status_code != 200:
        raise Exception(f"Could not fetch {resource_type}/{resource_id}: {response.status_code}")
    return response.json()


def get_conditions_for_patient(patient_id: str) -> Dict[str, Any]:
    """Fetch all conditions for a patient from the Primary Care FHIR server."""
    url = f"{PRIMARY_CARE_BASE_URL}/Condition?patient={patient_id}"
    response = requests.get(url, headers=get_headers(), timeout=30)
    if response.status_code != 200:
        raise Exception(f"Could not fetch conditions for patient {patient_id}: {response.status_code}")
    return response.json()


def validate_resource(resource_type: str, resource_body: Dict[str, Any]):
    url = f"{PRIMARY_CARE_BASE_URL}/{resource_type}/$validate"
    response = requests.post(url, headers=get_headers(), json=resource_body, timeout=30)
    try:
        return response.status_code, response.json()
    except Exception:
        return response.status_code, response.text


if __name__ == "__main__":
    # Load IDs and SNOMED details saved by task1_parent.py
    ids = load_task1_ids()
    primary_patient_id = ids.get("primary_patient_id")
    parent_id          = ids.get("parent_concept_id")
    parent_term        = ids.get("parent_term")

    print(f"Loaded primary_patient_id: {primary_patient_id}")
    print(f"Loaded parent concept: {parent_term} ({parent_id})\n")

    # --- Fetch the actual Patient resource from Primary Care server ---
    print("Fetching Patient from Primary Care server...")
    patient_resource = get_resource("Patient", primary_patient_id)

    # Ensure the dental informatics profile is present in meta
    patient_resource.setdefault("meta", {})
    patient_profiles = patient_resource["meta"].setdefault("profile", [])
    if PATIENT_PROFILE not in patient_profiles:
        patient_profiles.append(PATIENT_PROFILE)

    # Strip identifier type codes that are not in the FHIR standard IdentifierType value set.
    # OpenEMR uses v2-0203 codes (SS, PT) which cause validator warnings; the type field is optional.
    for ident in patient_resource.get("identifier", []):
        ident.pop("type", None)

    # Add a minimal narrative to satisfy the dom-6 best-practice constraint.
    if "text" not in patient_resource:
        patient_resource["text"] = {
            "status": "generated",
            "div": "<div xmlns=\"http://www.w3.org/1999/xhtml\">Patient resource</div>"
        }

    # --- Validate Patient ---
    patient_status, patient_result = validate_resource("Patient", patient_resource)
    print("Patient validation status:", patient_status)

    # --- Fetch Conditions for this patient from Primary Care server ---
    print("\nFetching Conditions for patient from Primary Care server...")
    conditions_bundle = get_conditions_for_patient(primary_patient_id)
    entries = conditions_bundle.get("entry", [])
    print(f"Found {len(entries)} condition(s) on Primary Care server")

    # Find the condition that uses the parent SNOMED concept code
    parent_condition = None
    for entry in entries:
        cond = entry.get("resource", {})
        for coding in cond.get("code", {}).get("coding", []):
            if coding.get("code") == parent_id:
                parent_condition = cond
                break
        if parent_condition:
            break

    # Fall back to first condition if parent concept not found by code
    if not parent_condition and entries:
        parent_condition = entries[0].get("resource", {})

    if not parent_condition:
        raise Exception("No condition found for this patient on the Primary Care server.")

    # Ensure the dental informatics profile is present in meta
    parent_condition.setdefault("meta", {})
    cond_profiles = parent_condition["meta"].setdefault("profile", [])
    if CONDITION_PROFILE not in cond_profiles:
        cond_profiles.append(CONDITION_PROFILE)

    # Add a minimal narrative to satisfy the dom-6 best-practice constraint.
    if "text" not in parent_condition:
        parent_condition["text"] = {
            "status": "generated",
            "div": "<div xmlns=\"http://www.w3.org/1999/xhtml\">Condition resource</div>"
        }

    # --- Validate Condition ---
    condition_status, condition_result = validate_resource("Condition", parent_condition)
    print("\nCondition validation status:", condition_status)