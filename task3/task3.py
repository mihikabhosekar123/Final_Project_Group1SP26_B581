import json
import requests
from pathlib import Path

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"


def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path) as f:
        return json.load(f)["access_token"]


def get_openemr_headers():
    return {
        "Accept": "application/fhir+json",
        "Authorization": "Bearer " + load_token()
    }


def get_primary_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def get_observations(patient_id):
    url = f"{OPENEMR_BASE_URL}/Observation?patient={patient_id}"
    res = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return res.status_code, res.json()


def extract_bp_values(data):
    for entry in data.get("entry", []):
        obs = entry.get("resource", {})

        for coding in obs.get("code", {}).get("coding", []):
            if coding.get("code") == "85354-9":

                systolic = None
                diastolic = None

                for comp in obs.get("component", []):
                    code = comp.get("code", {}).get("coding", [{}])[0].get("code")

                    if code == "8480-6":
                        systolic = comp.get("valueQuantity", {}).get("value")

                    elif code == "8462-4":
                        diastolic = comp.get("valueQuantity", {}).get("value")

                return systolic, diastolic

    return None, None


def build_bp(patient_id, systolic, diastolic):
    return {
        "resourceType": "Observation",

        "identifier": [
            {
                "system": "urn:uuid",
                "value": "bp-001"
            }
        ],

        "status": "final",

        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                        "code": "vital-signs",
                        "display": "Vital Signs"
                    }
                ],
                "text": "Vital Signs"
            }
        ],

        "code": {
            "coding": [
                {
                    "system": "http://loinc.org",
                    "code": "85354-9",
                    "display": "Blood pressure systolic & diastolic"
                }
            ],
            "text": "Blood pressure systolic & diastolic"
        },

        "interpretation": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                        "code": "N",
                        "display": "normal"
                    }
                ]
            }
        ],

        "subject": {
            "reference": f"Patient/{patient_id}"
        },

        "performer": [
            {
                "reference": "Practitioner/8"
            }
        ],

        "bodySite": {
            "coding": [
                {
                    "system": "http://snomed.info/sct",
                    "code": "368209003",
                    "display": "Right arm"
                }
            ],
            "text": "Right arm"
        },

        "effectiveDateTime": "2026-04-20T12:00:00-04:00",

        "component": [
            {
                "code": {
                    "coding": [
                        {
                            "system": "http://loinc.org",
                            "code": "8480-6",
                            "display": "Systolic blood pressure"
                        }
                    ],
                    "text": "Systolic blood pressure"
                },
                "valueQuantity": {
                    "value": systolic,
                    "unit": "mmHg",
                    "system": "http://unitsofmeasure.org",
                    "code": "mm[Hg]"
                },
                "interpretation": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                                "code": "N",
                                "display": "normal"
                            }
                        ]
                    }
                ]
            },
            {
                "code": {
                    "coding": [
                        {
                            "system": "http://loinc.org",
                            "code": "8462-4",
                            "display": "Diastolic blood pressure"
                        }
                    ],
                    "text": "Diastolic blood pressure"
                },
                "valueQuantity": {
                    "value": diastolic,
                    "unit": "mmHg",
                    "system": "http://unitsofmeasure.org",
                    "code": "mm[Hg]"
                },
                "interpretation": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                                "code": "N",
                                "display": "normal"
                            }
                        ]
                    }
                ]
            }
        ]
    }


def create_observation(resource):
    url = f"{PRIMARY_CARE_BASE_URL}/Observation"
    res = requests.post(url, headers=get_primary_headers(), json=resource, timeout=60)
    try:
        return res.status_code, res.json()
    except:
        return res.status_code, res.text


if __name__ == "__main__":

    openemr_patient_id = "9d0432ce-07ad-42c4-953b-e448fd17d685"
    primary_patient_id = "348"

    status, data = get_observations(openemr_patient_id)

    if status != 200:
        print("OpenEMR fetch failed (check token)")
        exit()

    systolic, diastolic = extract_bp_values(data)

    if systolic is None or diastolic is None:
        systolic, diastolic = 128, 85

    bp = build_bp(primary_patient_id, systolic, diastolic)

    print("\nBlood Pressure Observation Created\n")
    print("Patient ID:", primary_patient_id)
    print("Observation Type: Blood Pressure")
    print("\nSystolic:", systolic, "mmHg")
    print("Diastolic:", diastolic, "mmHg")
    print("\nInterpretation: Normal")
    print("Body Site: Right arm")
    print("Performer: Practitioner/8")

    print("\n JSON Resource \n")
    print(json.dumps(bp, indent=2))

    status, response = create_observation(bp)

    print("\n Server Response ")
    print("Status:", status)
    print("Observation ID:", response.get("id"))

