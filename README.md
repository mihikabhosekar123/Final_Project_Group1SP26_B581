# ETL Pipeline Final Project

**FHIR | SNOMED CT | ICD-10 | HL7 v2 | Python**

End-to-end ETL pipeline that demonstrates healthcare data interoperability across modern FHIR-based systems and legacy HL7 v2 systems. Built for the B581 Health Information Standards course.

---

## Project website

The full project documentation, presentation content, team contributions, and insights live on the GitHub Pages site generated from `docs/`:

**[View the project website](https://pages.github.iu.edu/mbhoseka/Final_Project_Group1SP26_B581/)**

---

## What it does

| Stage | What happens |
|-------|--------------|
| Extract | Pull a patient, conditions, observations, and procedures from the OpenEMR FHIR server using OAuth2 authentication and FHIR search parameters. |
| Transform | Walk SNOMED CT parent and child relationships via the Hermes terminology server. Translate SNOMED to ICD-10 for legacy interoperability. |
| Load | POST cleaned FHIR resources (Patient, Condition, Observation, Procedure) to the Primary Care EHR target server with `meta.profile` validation. |
| Interoperate | Convert the resulting FHIR record into an HL7 v2 ADT_A01 message for legacy system consumers. |

The work is broken into five Python tasks, each runnable standalone.

---

## Servers

| Role | Base URL | Auth |
|------|----------|------|
| Source FHIR (OpenEMR) | `https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir/` | OAuth2 |
| Hermes terminology | `http://159.203.121.13:8080/v1/snomed/` | None |
| Target FHIR (Primary Care EHR) | `http://159.203.105.138:8080/fhir/` | None |

All three URLs are centralised in `credentials.py`.

---

## Requirements

- Python 3.10 or newer
- `pip install -r requirements.txt`

Dependencies: `requests`, `hl7apy`, `python-dotenv`.

---

## One-time setup (OAuth)

The OpenEMR API requires an OAuth2 access token. The token files live in `src/data/` and are listed in `.gitignore` so they never reach the public repo.

```bash
# 1. Register the client with OpenEMR (writes client_id.txt and client_secret.txt).
python src/registration.py

# 2. Open the OpenEMR authorize page in your browser.
python src/authorization_code.py

# 3. After logging in, copy the redirected URL out of the browser and save it
#    as src/data/url_from_browser.txt.

# 4. Exchange the code for an access token (writes src/data/access_token.json).
python src/access_token.py

# Whenever a task starts returning 401 Unauthorized, refresh:
python src/refresh_token.py
```

---

## Running the ETL tasks

**Order matters: Task 1 must run first** because it creates the Primary Care Patient and writes its ID to `src/data/new_primary_care_patient_id.txt`. Tasks 2-5 read that file.

Run each from the project root:

```bash
# Task 1: extract patient, transform via SNOMED parent, load Patient + Condition.
python task1/task1_parent.py

# Validate the Patient and parent Condition against their FHIR profiles.
python task1/Validate_resources.py

# Task 2: walk to a SNOMED child concept, load a child Condition.
python task2/task2.py

# Validate the child Condition against its FHIR profile.
python task2/validation.py

# Task 3: load a Blood Pressure Observation.
python task3/task3.py

# Task 4: load a Procedure (Colonoscopy).
python task4/task4.py

# Task 5: generate the HL7 v2 ADT_A01 message; saved to task5/data/hl7_output.txt.
python task5/task5.py
```

---

## What is NOT committed (gitignored)

- `.venv/`, `.idea/`, `__pycache__/`
- `src/data/access_token.json`, `src/data/client_id.txt`, `src/data/client_secret.txt`, `src/data/url_from_browser.txt`
- `src/data/new_primary_care_patient_id.txt`
- `task5/data/hl7_output.txt`
- `.env`

See `.gitignore` for the full list.

---

## Team contributions

Detailed roles and individual contributions are on the [Team page](docs/team.md) of the project website.