"""
MedGraphRAG - Medical Entity Dictionaries
Pre-built cardiovascular entity lists for fast keyword NER.
"""

# ─────────────────────────────────────────────────────────────────────────────
# DISEASES (Cardiovascular + Common Co-morbidities)
# ─────────────────────────────────────────────────────────────────────────────
DISEASES = [
    # Coronary Artery Disease
    "stemi", "nstemi", "acute myocardial infarction", "myocardial infarction",
    "unstable angina", "stable angina", "angina pectoris", "acs",
    "acute coronary syndrome", "coronary artery disease",
    # Heart Failure
    "heart failure", "hfref", "hfpef", "hfmref", "acute heart failure",
    "chronic heart failure", "cardiogenic shock", "cardiac tamponade",
    "dilated cardiomyopathy", "hypertrophic cardiomyopathy", "restrictive cardiomyopathy",
    "cardiac amyloidosis", "takotsubo", "myocarditis",
    # Arrhythmias
    "atrial fibrillation", "atrial flutter", "svt", "supraventricular tachycardia",
    "ventricular tachycardia", "ventricular fibrillation", "cardiac arrest",
    "sudden cardiac death", "wolff-parkinson-white", "wpw", "long qt syndrome",
    "brugada syndrome", "sick sinus syndrome", "av block", "bundle branch block",
    "bradycardia", "tachycardia",
    # Valvular Disease
    "aortic stenosis", "aortic regurgitation", "mitral stenosis", "mitral regurgitation",
    "tricuspid regurgitation", "pulmonary stenosis", "infective endocarditis",
    "mitral valve prolapse", "rheumatic heart disease",
    # Vascular
    "aortic dissection", "aortic aneurysm", "pulmonary embolism", "deep vein thrombosis",
    "peripheral artery disease", "stroke", "ischaemic stroke", "haemorrhagic stroke",
    "transient ischaemic attack", "tia", "carotid stenosis",
    # Hypertension & Risk Factors
    "hypertension", "arterial hypertension", "pulmonary arterial hypertension",
    "pulmonary hypertension", "diabetes mellitus", "type 2 diabetes", "dyslipidaemia",
    "hypercholesterolaemia", "chronic kidney disease", "renal failure",
    # Pericardial
    "pericarditis", "pericardial effusion", "constrictive pericarditis",
    # Congenital
    "congenital heart disease", "atrial septal defect", "ventricular septal defect",
    "patent foramen ovale", "tetralogy of fallot", "coarctation of aorta",
]

# ─────────────────────────────────────────────────────────────────────────────
# DRUGS (Generic names, common ESC-referenced drugs)
# ─────────────────────────────────────────────────────────────────────────────
DRUGS = [
    # Anticoagulants
    "warfarin", "heparin", "enoxaparin", "fondaparinux", "apixaban", "rivaroxaban",
    "dabigatran", "edoxaban", "bivalirudin", "alteplase", "tenecteplase", "streptokinase",
    # Antiplatelets
    "aspirin", "clopidogrel", "ticagrelor", "prasugrel", "abciximab",
    # Beta-blockers
    "metoprolol", "carvedilol", "bisoprolol", "atenolol", "nebivolol",
    "labetalol", "esmolol", "propranolol", "sotalol",
    # ACE Inhibitors
    "ramipril", "lisinopril", "enalapril", "captopril", "perindopril",
    "fosinopril", "trandolapril",
    # ARBs
    "valsartan", "losartan", "candesartan", "olmesartan", "irbesartan", "telmisartan",
    # ARNIs
    "sacubitril", "sacubitril/valsartan", "entresto",
    # MRAs
    "spironolactone", "eplerenone", "finerenone",
    # SGLT2 Inhibitors
    "dapagliflozin", "empagliflozin", "sotagliflozin", "canagliflozin",
    # Diuretics
    "furosemide", "torasemide", "hydrochlorothiazide", "chlortalidone", "indapamide",
    # Statins
    "atorvastatin", "rosuvastatin", "simvastatin", "pravastatin", "fluvastatin",
    # Calcium Channel Blockers
    "amlodipine", "nifedipine", "diltiazem", "verapamil", "felodipine", "lercanidipine",
    # Nitrates
    "nitroglycerine", "isosorbide mononitrate", "isosorbide dinitrate",
    # Antiarrhythmics
    "amiodarone", "flecainide", "propafenone", "dronedarone", "ivabradine",
    "adenosine", "atropine", "lidocaine", "mexiletine",
    # Vasopressors / Inotropes
    "dopamine", "dobutamine", "norepinephrine", "adrenaline", "epinephrine",
    "milrinone", "levosimendan", "vasopressin", "phenylephrine",
    # Cholesterol & Other
    "ezetimibe", "evolocumab", "alirocumab", "colchicine", "digoxin",
    # Diabetes
    "metformin", "insulin", "glipizide", "sitagliptin", "liraglutide", "semaglutide",
]

# ─────────────────────────────────────────────────────────────────────────────
# SYMPTOMS
# ─────────────────────────────────────────────────────────────────────────────
SYMPTOMS = [
    "chest pain", "dyspnoea", "shortness of breath", "palpitations", "syncope",
    "pre-syncope", "dizziness", "fatigue", "oedema", "peripheral oedema",
    "orthopnoea", "paroxysmal nocturnal dyspnoea", "cough", "haemoptysis",
    "cyanosis", "peripheral cyanosis", "clubbing", "jugular venous distension",
    "murmur", "heart murmur", "bradycardia", "tachycardia", "irregular pulse",
    "hypotension", "hypertension", "fever", "weight gain", "weight loss",
    "nausea", "vomiting", "diaphoresis", "cold sweat", "anxiety",
]

# ─────────────────────────────────────────────────────────────────────────────
# EXAMS & PROCEDURES
# ─────────────────────────────────────────────────────────────────────────────
EXAMS = [
    # Non-invasive
    "ecg", "electrocardiogram", "echocardiography", "echocardiogram",
    "transthoracic echocardiography", "transoesophageal echocardiography",
    "stress echocardiography", "cardiac mri", "cardiac ct", "ct angiography",
    "coronary ct angiography", "pet scan", "nuclear imaging", "spect",
    "exercise stress test", "tilt table test", "holter monitor",
    "ambulatory blood pressure monitoring",
    # Invasive
    "coronary angiography", "cardiac catheterisation", "right heart catheterisation",
    "electrophysiology study", "coronary angioplasty", "pci",
    "percutaneous coronary intervention", "cabg", "coronary artery bypass graft",
    "tavi", "tavr", "valve replacement", "ablation", "cardioversion",
    "defibrillation", "icd implantation", "crt implantation", "pacemaker",
    # Labs
    "troponin", "troponin i", "troponin t", "bnp", "nt-probnp", "ck-mb",
    "d-dimer", "complete blood count", "creatinine", "gfr", "egfr",
    "potassium", "sodium", "haemoglobin", "prothrombin time", "inr",
    "lipid panel", "ldl", "hdl", "hba1c",
]

# ─────────────────────────────────────────────────────────────────────────────
# ESC GUIDELINE SOURCE MAP
# ─────────────────────────────────────────────────────────────────────────────
GUIDELINE_SOURCE_MAP = {
    "ehae179": "ESC 2021 Guidelines on Cardiovascular Disease Prevention",
    "ehad194": "ESC 2022 Guidelines on Cardio-Oncology",
    "ehab368": "ESC 2021 Guidelines on Cardiac Pacing and CRT",
    "ehac262": "ESC 2022 Guidelines on Ventricular Arrhythmias and SCD",
    "ehad191": "ESC 2022 Guidelines on Heart Failure",
    "ehae176": "ESC 2023 Guidelines on Endocarditis",
    "ehae178": "ESC 2023 Guidelines on Acute Coronary Syndromes",
    "ehab484": "ESC 2021 Guidelines on Valvular Heart Disease",
    "ehaf194": "ESC 2024 Guidelines on Atrial Fibrillation",
    "ehaf192": "ESC 2024 Guidelines on Chronic Coronary Syndromes",
    "ehae177": "ESC 2023 Guidelines on Hypertension",
    "ehab066": "ESC 2020 Guidelines on ACHD",
    "ehab115": "ESC 2020 Guidelines on NSTE-ACS",
    "ehab320": "ESC 2021 Guidelines on Aortic Diseases",
    "ehab522": "ESC 2021 Guidelines on Pulmonary Embolism",
    "ehac164": "ESC 2022 Guidelines on Cardiomyopathies",
    "ehab759": "ESC 2022 Guidelines on Pulmonary Hypertension",
}
