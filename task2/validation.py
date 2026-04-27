import requests
from typing import Dict, Any

PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"


def get_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def validate_resource(resource_type: str, resource_body: Dict[str, Any]):
    url = f"{PRIMARY_CARE_BASE_URL}/{resource_type}/$validate"
    response = requests.post(url, headers=get_headers(), json=resource_body, timeout=30)

    try:
        return response.status_code, response.json()
    except Exception:
        return response.status_code, response.text


if __name__ == "__main__":
    patient_resource = {
        "resourceType": "Patient",
        "meta": {
            "profile": [
                "http://hl7.org/fhir/us/core/StructureDefinition/us-core-patient"
            ]
        },
        "name": [
            {
                "family": "Smith",
                "given": ["Emma"]
            }
        ],
        "gender": "female",
        "birthDate": "2012-04-30"
    }

    condition_resource = {
        "resourceType": "Condition",
        "meta": {
            "profile": [
                "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns"
            ]
        },
        "clinicalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                    "code": "active",
                    "display": "Active"
                }
            ]
        },
        "verificationStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                    "code": "confirmed",
                    "display": "Confirmed"
                }
            ]
        },
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                        "code": "problem-list-item",
                        "display": "Problem List Item"
                    }
                ],
                "text": "Problem List Item"
            }
        ],
        "code": {
            "text": "Hypertensive disorder, systemic arterial (disorder)"
        },
        "subject": {
            "reference": "Patient/{9d0432ce-07ad-42c4-953b-e448fd17d685}"
        }
    }

    patient_status, patient_result = validate_resource("Patient", patient_resource)
    print("Patient validation status:", patient_status)
    print("Patient validation response:", patient_result)

    condition_status, condition_result = validate_resource("Condition", condition_resource)
    print("\nCondition validation status:", condition_status)
    print("Condition validation response:", condition_result)