# OpenEMR API Reference

## Quick Start

Tokens are stored in `.env.local` at the project root. To use the API:

```bash
source .env.local
curl -sk https://localhost:9300/apis/default/fhir/Patient?_count=5 \
  -H "Authorization: Bearer $OPENEMR_ACCESS_TOKEN"
```

### Token Lifetimes

| Token | Lifetime | Source |
|-------|----------|--------|
| Access token | **1 hour** (`PT1H`) | `AuthorizationController.php:110` |
| Refresh token | **3 months** (`P3M`) | `AuthorizationController.php:111` |

When the access token expires, use the refresh token to get a new pair (no browser needed):

```bash
source .env.local
curl -sk -X POST https://localhost:9300/oauth2/default/token \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'grant_type=refresh_token' \
  --data-urlencode "client_id=$OPENEMR_CLIENT_ID" \
  --data-urlencode "client_secret=$OPENEMR_CLIENT_SECRET" \
  --data-urlencode "refresh_token=$OPENEMR_REFRESH_TOKEN"
```

The response includes a new `access_token` and a new `refresh_token`. Update `.env.local` with both — the old refresh token is invalidated after use.

The browser-based authorization flow is only needed **once**. After that, refresh tokens keep the chain alive for up to 3 months of inactivity.

---

## Authentication Details

OpenEMR uses OAuth 2.0 with OpenID Connect. The Authorization Code flow is required for full API access — the Password Grant only works with basic scopes (`api:oemr`, `api:fhir`, `api:port`) and cannot access resource-level endpoints.

### Prerequisites

The dev Docker environment (`docker/development-easy`) comes pre-configured with:
- REST API enabled
- FHIR API enabled
- Password Grant enabled
- Site address set to `https://localhost:9300`

### Step 1: Register a Client

```bash
curl -sk -X POST https://localhost:9300/oauth2/default/registration \
  -H 'Content-Type: application/json' \
  --data '{
    "application_type": "private",
    "redirect_uris": ["https://localhost:9300/swagger/oauth2-redirect.html"],
    "post_logout_redirect_uris": ["https://localhost:9300"],
    "client_name": "my-app",
    "token_endpoint_auth_method": "client_secret_post",
    "contacts": ["admin@openemr.local"],
    "scope": "openid offline_access api:oemr api:fhir api:port user/Patient.read user/AllergyIntolerance.read user/Encounter.read user/Appointment.read user/Practitioner.read user/Condition.read user/Medication.read user/MedicationRequest.read user/Immunization.read user/Procedure.read user/Observation.read user/Location.read user/Organization.read user/CarePlan.read user/CareTeam.read user/Coverage.read user/DiagnosticReport.read user/DocumentReference.read user/Goal.read user/Device.read user/patient.read user/encounter.read user/vital.read user/allergy.read user/appointment.read user/facility.read user/practitioner.read user/medication.read user/drug.read user/insurance.read user/procedure.read"
  }'
```

Save the `client_id` and `client_secret` from the response.

### Step 2: Enable the Client in the Database

New authorization_code clients are **disabled by default** (`is_enabled = 0`) and require admin approval. For local dev, enable directly:

```bash
docker compose exec mysql mariadb -u openemr -popenemr openemr \
  -e "UPDATE oauth_clients SET is_enabled = 1 WHERE client_id = 'YOUR_CLIENT_ID';"
```

Without this step, the token exchange will fail with `invalid_client`.

### Step 3: Authorization Code Flow (Browser Required)

The authorization code flow requires a browser to handle login and consent.

**Authorization URL:**
```
https://localhost:9300/oauth2/default/authorize
  ?response_type=code
  &client_id=YOUR_CLIENT_ID
  &redirect_uri=https://localhost:9300/swagger/oauth2-redirect.html
  &scope=openid api:oemr api:fhir user/Patient.read user/Encounter.read ...
  &state=random-state-value
```

This redirects to a login page. Credentials: `admin` / `pass`

After login, a consent screen lists requested scopes. Click "Authorize".

The browser redirects to the `redirect_uri` with a `?code=...` parameter.

**Exchange the code for a token:**
```bash
curl -sk -X POST https://localhost:9300/oauth2/default/token \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'grant_type=authorization_code' \
  --data-urlencode 'client_id=YOUR_CLIENT_ID' \
  --data-urlencode 'client_secret=YOUR_CLIENT_SECRET' \
  --data-urlencode 'redirect_uri=https://localhost:9300/swagger/oauth2-redirect.html' \
  --data-urlencode 'code=THE_AUTH_CODE'
```

The response includes `access_token`, `id_token`, and `refresh_token`.

### Automated Auth via Playwright

Since the auth code flow requires a browser, use Playwright to automate it:

1. Register client via API
2. Enable client in database
3. Navigate to authorization URL
4. Fill login form (`admin` / `pass`)
5. Click "Authorize" on consent screen
6. Extract `code` from redirect URL
7. Exchange code for token via POST

Key Playwright selectors for the login/consent pages:
- Login username: `input[name="username"]`
- Login password: `input[name="password"]`
- Login submit: `button[type="submit"]`
- Consent authorize: `button[name="proceed"]`

### Swagger UI (Interactive)

For manual testing: https://localhost:9300/swagger

Use devtools to register a Swagger-compatible client:
```bash
docker compose exec openemr /root/devtools register-oauth2-client
```

### Password Grant (Limited)

Only works for basic scopes — cannot access resource-level endpoints like `/api/patient` or `/fhir/Patient`.

```bash
curl -sk -X POST https://localhost:9300/oauth2/default/token \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'grant_type=password' \
  --data-urlencode 'client_id=YOUR_CLIENT_ID' \
  --data-urlencode 'client_secret=YOUR_CLIENT_SECRET' \
  --data-urlencode 'user_role=users' \
  --data-urlencode 'username=admin' \
  --data-urlencode 'password=pass' \
  --data-urlencode 'scope=openid api:oemr api:fhir api:port'
```

Password grant clients are auto-enabled (`is_enabled = 1`), but the token only carries broad API scopes — resource-level scopes (e.g. `user/Patient.read`) are rejected at registration time.

---

## API Endpoints

Base URLs:
- Standard REST: `https://localhost:9300/apis/default/api/`
- FHIR R4: `https://localhost:9300/apis/default/fhir/`

All requests require: `Authorization: Bearer YOUR_ACCESS_TOKEN`

### Endpoints with Data (Synthea + Demo Patients)

#### Standard REST API

| Endpoint | Method | Records | Notes |
|----------|--------|---------|-------|
| `/api/patient` | GET | 101 | Full demographics: name, DOB, address, city, state, language |
| `/api/patient/{uuid}` | GET | - | Single patient by UUID |
| `/api/facility` | GET | 1 | Clinic info: name, phone, fax, address |
| `/api/appointment` | GET | 7+ | Appointments with provider UUIDs, dates, status |
| `/api/patient/{pid}/encounter` | GET | varies | Patient encounters (use pid, not uuid) |
| `/api/patient/{pid}/medication` | GET | varies | Medication lists (e.g. Lisinopril) |

#### FHIR R4 API

| Endpoint | Method | Records | Sample Fields |
|----------|--------|---------|---------------|
| `/fhir/Patient` | GET | 101 | identifier, name, gender, birthDate, address, telecom |
| `/fhir/Encounter` | GET | many | status, class, type, subject, period, reasonCode |
| `/fhir/Condition` | GET | many | clinicalStatus, verificationStatus, code (e.g. "HTN"), subject |
| `/fhir/Observation` | GET | many | LOINC-coded vitals panels, effectiveDateTime, subject, encounter |
| `/fhir/AllergyIntolerance` | GET | many | clinicalStatus, category, code, patient |
| `/fhir/MedicationRequest` | GET | many | status, intent, medicationCodeableConcept, authoredOn |
| `/fhir/Immunization` | GET | many | vaccineCode, occurrenceDateTime, patient |
| `/fhir/Procedure` | GET | many | code (e.g. "Medication reconciliation"), subject, encounter |
| `/fhir/DiagnosticReport` | GET | many | status, category, code, subject, effectiveDateTime |
| `/fhir/Location` | GET | 114 | name, status, telecom, address |
| `/fhir/Organization` | GET | 4 | name, type, telecom, address |
| `/fhir/Coverage` | GET | 2 | subscriberId, beneficiary, payor, period |
| `/fhir/Appointment` | GET | 5+ | status, appointmentType, start, end, participant |

**Patient-scoped FHIR queries** (append `?patient={uuid}`):
```
/fhir/Condition?patient={uuid}
/fhir/Observation?patient={uuid}
/fhir/Encounter?patient={uuid}
/fhir/MedicationRequest?patient={uuid}
/fhir/AllergyIntolerance?patient={uuid}
/fhir/Immunization?patient={uuid}
/fhir/Procedure?patient={uuid}
```

Use `_count` parameter to limit results: `/fhir/Patient?_count=10`

### Endpoints with No Data

| Endpoint | Notes |
|----------|-------|
| `/fhir/Practitioner` | 0 records (no practitioner FHIR resources created) |
| `/fhir/CarePlan` | 0 records |
| `/fhir/CareTeam` | 0 records |
| `/fhir/Goal` | 0 records |
| `/fhir/Device` | 0 records |
| `/fhir/DocumentReference` | 0 records |
| `/fhir/Medication` | 0 records (medications are inline in MedicationRequest) |
| `/api/practitioner` | 0 records |

### Endpoints with Issues

| Endpoint | Issue |
|----------|-------|
| `/api/patient/{pid}/vital` | 404 - Route not found |
| `/api/patient/{pid}/procedure` | 404 - Route not found |
| `/api/patient/{pid}/drug` | 404 - Route not found |
| `/api/patient/{pid}/allergy` | 500 - Malformed UTF-8 encoding error |
| `/api/patient/{pid}/insurance` | 500 - UUID validation error |
| `/api/patient/{pid}/medical_problem` | 401 - Requires additional scope |

### No-Auth Endpoints

| Endpoint | Returns |
|----------|---------|
| `/fhir/metadata` | FHIR CapabilityStatement (R4, version 4.0.1) |
| `/fhir/.well-known/smart-configuration` | SMART on FHIR configuration |
| `/oauth2/default/.well-known/openid-configuration` | OIDC discovery document |

---

## Scopes Reference

### API-Level Scopes
- `api:oemr` — Access standard REST API (`/api/`)
- `api:fhir` — Access FHIR API (`/fhir/`)
- `api:port` — Access Portal API (`/portal/`)

### FHIR Resource Scopes (user context)
Format: `user/{Resource}.{permission}` where permission is `read`, `write`, or `cruds`

Key scopes for read access:
```
user/Patient.read
user/Encounter.read
user/Condition.read
user/Observation.read
user/AllergyIntolerance.read
user/MedicationRequest.read
user/Immunization.read
user/Procedure.read
user/DiagnosticReport.read
user/Coverage.read
user/Appointment.read
user/Organization.read
user/Location.read
user/DocumentReference.read
user/CarePlan.read
user/CareTeam.read
user/Goal.read
user/Device.read
user/Practitioner.read
```

### Standard REST Scopes (user context, lowercase)
```
user/patient.read
user/encounter.read
user/vital.read
user/allergy.read
user/appointment.read
user/facility.read
user/practitioner.read
user/medication.read
user/drug.read
user/insurance.read
user/procedure.read
```

Full scope list available inside the Docker container at:
```
/var/www/localhost/htdocs/openemr/docker/library/api-scope-listing
```

---

## Database Direct Access

For bypassing the API during development:

```bash
docker compose exec mysql mariadb -u openemr -popenemr openemr
```

Key tables:
| Table | Contents |
|-------|----------|
| `patient_data` | Patient demographics (101 records) |
| `form_encounter` | Encounters |
| `lists` | Allergies (`type='allergy'`), conditions (`type='medical_problem'`), medications (`type='medication'`) |
| `immunizations` | Immunization records |
| `prescriptions` | Prescriptions |
| `form_vitals` | Vital signs |
| `procedure_order` | Procedure orders |
| `documents` | Clinical documents |
| `facility` | Facility/clinic info |
| `users` | Provider/user accounts |
| `oauth_clients` | Registered OAuth2 clients |
