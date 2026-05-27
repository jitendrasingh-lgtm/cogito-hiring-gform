/**
 * Cogito Tech Hiring Platform — Google Apps Script
 * ─────────────────────────────────────────────────
 * SETUP STEPS:
 *   1. Open your Google Form → ⋮ → Script editor
 *   2. Paste this entire file
 *   3. Set FASTAPI_URL below to your deployed FastAPI server URL
 *   4. Set OPENING_ID to the opening_id you created via POST /openings
 *   5. Save, then: Triggers → Add trigger → onFormSubmit → Form submit
 *   6. Grant permissions when prompted
 *
 * GOOGLE FORM QUESTION TITLES must match exactly what's listed in
 * FIELD_MAP below. Copy-paste them when building your form.
 */

// ── CONFIG ────────────────────────────────────────────────────────────────────
var FASTAPI_URL = "https://your-fastapi-server.com";  // ← change this to your server URL
// Opening ID comes from the pre-filled form URL — no need to change anything here.
// ─────────────────────────────────────────────────────────────────────────────

/**
 * Maps Google Form question titles → API field names.
 * The key  = exact question title in your Google Form
 * The value = field name expected by the FastAPI /submit endpoint
 */
var FIELD_MAP = {
  // Personal
  "Full Name":                        "name",
  "Phone Number":                     "phone",
  "Email Address":                    "email",
  "Date of Birth (DD-MM-YYYY)":       "dob",
  "Gender":                           "gender",

  // Location
  "Current City":                     "current_city",
  "Current State":                    "current_state",
  "Locality / Area":                  "locality",
  "Does your family live in Delhi NCR?": "family_in_ncr",
  "Family City (if NCR)":             "family_city",

  // Education
  "Highest Education Level":          "education_level",
  "Do you have a Diploma or Certification?": "has_diploma_or_certification",
  "Diploma / Certification Details":  "diploma_details",

  // Skills
  "Computer Skills Level":            "computer_skill_level",
  "Excel / Spreadsheet Skills":       "excel_skill_level",

  // Degree
  "Are you currently pursuing a degree?": "has_ongoing_degree",
  "Exam Mode (if pursuing degree)":   "degree_exam_mode",

  // Availability
  "Notice Period (in days)":          "notice_period_days",
  "Comfortable with Rotating Sundays?": "comfortable_rotating_sundays",
  "Comfortable with Night Shifts?":   "comfortable_night_shift",
  "PF Deduction Preference":          "pf_deduction_preference",

  // Hidden field — pre-filled automatically by the HR dashboard per opening
  "Opening ID":                        "opening_id",
};

/** Values in Google Form that should become boolean true */
var TRUE_VALUES = ["yes", "true", "yes, i'm comfortable", "yes, family is in delhi ncr",
                   "yes (distance / correspondence)", "i want pf deduction"];

/** Education answer normalisation */
var EDU_MAP = {
  "10th pass": "10th",
  "12th pass": "12th",
  "graduate (any stream)": "graduate",
};

/** Computer skill normalisation */
var COMPUTER_MAP = {
  "no computer skills": "none",
  "basic (can use browser, email)": "basic",
  "confident (ms office, data entry)": "confident",
};

/** Excel skill normalisation */
var EXCEL_MAP = {
  "no experience": "none",
  "basic (can open/edit files)": "basic",
  "proficient (formulas, filters)": "proficient",
};


// ── MAIN TRIGGER ──────────────────────────────────────────────────────────────

function onFormSubmit(e) {
  try {
    var payload = buildPayload(e.response);
    var result  = callFastAPI(payload);
    Logger.log("API response: " + JSON.stringify(result));
  } catch (err) {
    Logger.log("ERROR in onFormSubmit: " + err.toString());
    // Optionally email yourself on errors:
    // MailApp.sendEmail("your@email.com", "Form Submit Error", err.toString());
  }
}


// ── PAYLOAD BUILDER ───────────────────────────────────────────────────────────

function buildPayload(formResponse) {
  var itemResponses = formResponse.getItemResponses();
  var payload = {};  // opening_id comes from the "Opening ID" pre-filled field

  for (var i = 0; i < itemResponses.length; i++) {
    var title = itemResponses[i].getItem().getTitle();
    var raw   = itemResponses[i].getResponse();
    var field = FIELD_MAP[title];

    if (!field) continue;  // question not in map — skip

    payload[field] = normalise(field, raw);
  }

  return payload;
}


function normalise(field, raw) {
  if (raw === null || raw === undefined || raw === "") return "";

  var val = raw.toString().trim().toLowerCase();

  // Boolean fields
  if (["family_in_ncr", "has_diploma_or_certification",
       "has_ongoing_degree", "comfortable_rotating_sundays",
       "comfortable_night_shift"].indexOf(field) !== -1) {
    return TRUE_VALUES.indexOf(val) !== -1;
  }

  // Integer fields
  if (field === "notice_period_days") {
    var n = parseInt(raw, 10);
    return isNaN(n) ? 0 : n;
  }

  // Education normalisation
  if (field === "education_level") {
    return EDU_MAP[val] || val;
  }

  // Computer skill normalisation
  if (field === "computer_skill_level") {
    return COMPUTER_MAP[val] || val;
  }

  // Excel skill normalisation
  if (field === "excel_skill_level") {
    return EXCEL_MAP[val] || val;
  }

  // PF preference
  if (field === "pf_deduction_preference") {
    return val.indexOf("want pf") !== -1 ? "yes" : "no";
  }

  // Degree exam mode
  if (field === "degree_exam_mode") {
    return val.indexOf("offline") !== -1 ? "offline" : "online";
  }

  return raw.toString().trim();
}


// ── HTTP CALL ─────────────────────────────────────────────────────────────────

function callFastAPI(payload) {
  var options = {
    method:      "post",
    contentType: "application/json",
    payload:     JSON.stringify(payload),
    muteHttpExceptions: true,
  };

  var response = UrlFetchApp.fetch(FASTAPI_URL + "/submit", options);
  var code     = response.getResponseCode();
  var body     = response.getContentText();

  if (code !== 201 && code !== 200) {
    throw new Error("FastAPI returned HTTP " + code + ": " + body);
  }

  return JSON.parse(body);
}


// ── UTILITY: Test with dummy data (run manually from Script Editor) ───────────

function testSubmit() {
  var dummy = {
    opening_id:                    OPENING_ID,
    name:                          "Test Candidate",
    phone:                         "9876543210",
    email:                         "test@example.com",
    dob:                           "01-01-2000",
    gender:                        "Male",
    current_city:                  "Noida",
    current_state:                 "Uttar Pradesh",
    locality:                      "Sector 62",
    family_in_ncr:                 true,
    family_city:                   "",
    education_level:               "graduate",
    has_diploma_or_certification:  false,
    diploma_details:               "",
    computer_skill_level:          "confident",
    excel_skill_level:             "basic",
    has_ongoing_degree:            false,
    degree_exam_mode:              "online",
    notice_period_days:            0,
    comfortable_rotating_sundays:  true,
    comfortable_night_shift:       false,
    pf_deduction_preference:       "no",
  };

  var result = callFastAPI(dummy);
  Logger.log(JSON.stringify(result, null, 2));
}
