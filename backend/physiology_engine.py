"""
MedGraphRAG - Physiology Engine
Mathematical simulation of patient vital signs.
Responds realistically to diagnoses, interventions, medications, and time.
"""
import random
from typing import Dict, Optional

# ─────────────────────────────────────────────────────────────────────────────
# DRUG DATABASE - Each drug modifies vitals by defined deltas
# ─────────────────────────────────────────────────────────────────────────────
DRUG_EFFECTS: Dict[str, Dict] = {
    # Vasopressors / Inotropes
    "adrenaline": {"hr": +30, "sbp": +25, "dbp": +10, "spo2": +2, "rr": +4},
    "epinephrine": {"hr": +30, "sbp": +25, "dbp": +10, "spo2": +2, "rr": +4},
    "αδρεναλίνη": {"hr": +30, "sbp": +25, "dbp": +10, "spo2": +2, "rr": +4},
    "norepinephrine": {"hr": -5, "sbp": +30, "dbp": +15, "spo2": +1, "rr": 0},
    "dopamine": {"hr": +15, "sbp": +20, "dbp": +8, "spo2": +1, "rr": +2},
    "dobutamine": {"hr": +20, "sbp": +10, "dbp": -5, "spo2": +3, "rr": +2},
    "vasopressin": {"hr": -5, "sbp": +25, "dbp": +12, "spo2": 0, "rr": 0},
    
    # Opioids / Sedatives
    "morphine": {"hr": -10, "sbp": -15, "dbp": -8, "spo2": -3, "rr": -4},
    "μορφίνη": {"hr": -10, "sbp": -15, "dbp": -8, "spo2": -3, "rr": -4},
    "fentanyl": {"hr": -8, "sbp": -12, "dbp": -6, "spo2": -4, "rr": -5},
    "midazolam": {"hr": -5, "sbp": -10, "dbp": -5, "spo2": -2, "rr": -3},
    "propofol": {"hr": -10, "sbp": -20, "dbp": -10, "spo2": -2, "rr": -5},
    
    # Antiarrhythmics
    "amiodarone": {"hr": -20, "sbp": -10, "dbp": -5, "spo2": 0, "rr": 0},
    "αμιωδαρόνη": {"hr": -20, "sbp": -10, "dbp": -5, "spo2": 0, "rr": 0},
    "lidocaine": {"hr": -8, "sbp": -5, "dbp": -3, "spo2": 0, "rr": 0},
    "adenosine": {"hr": -40, "sbp": -5, "dbp": -2, "spo2": -1, "rr": +2},
    "atropine": {"hr": +25, "sbp": +5, "dbp": +3, "spo2": +1, "rr": 0},
    "ατροπίνη": {"hr": +25, "sbp": +5, "dbp": +3, "spo2": +1, "rr": 0},
    
    # Antihypertensives / Rate control
    "metoprolol": {"hr": -20, "sbp": -15, "dbp": -8, "spo2": 0, "rr": -2},
    "μετοπρολόλη": {"hr": -20, "sbp": -15, "dbp": -8, "spo2": 0, "rr": -2},
    "labetalol": {"hr": -15, "sbp": -25, "dbp": -12, "spo2": 0, "rr": 0},
    "esmolol": {"hr": -25, "sbp": -15, "dbp": -8, "spo2": 0, "rr": 0},
    "diltiazem": {"hr": -18, "sbp": -12, "dbp": -6, "spo2": 0, "rr": 0},
    "verapamil": {"hr": -20, "sbp": -15, "dbp": -8, "spo2": 0, "rr": 0},
    "nitroglycerine": {"hr": +8, "sbp": -20, "dbp": -10, "spo2": +2, "rr": 0},
    "νιτρογλυκερίνη": {"hr": +8, "sbp": -20, "dbp": -10, "spo2": +2, "rr": 0},
    
    # Anticoagulants / Thrombolytics (no direct hemodynamic effect)
    "heparin": {"hr": 0, "sbp": 0, "dbp": 0, "spo2": 0, "rr": 0},
    "tpa": {"hr": -5, "sbp": +10, "dbp": +5, "spo2": +3, "rr": -2},  # reperfusion effect
    
    # Oxygen / Ventilation support
    "oxygen": {"hr": -5, "sbp": 0, "dbp": 0, "spo2": +8, "rr": -3},
    "οξυγόνο": {"hr": -5, "sbp": 0, "dbp": 0, "spo2": +8, "rr": -3},
    "intubation": {"hr": +10, "sbp": +15, "dbp": +8, "spo2": +10, "rr": -10},
    "διασωλήνωση": {"hr": +10, "sbp": +15, "dbp": +8, "spo2": +10, "rr": -10},
    
    # Fluids
    "normal saline": {"hr": -8, "sbp": +15, "dbp": +8, "spo2": +1, "rr": -1},
    "ringer": {"hr": -8, "sbp": +15, "dbp": +8, "spo2": +1, "rr": -1},
    "fluid": {"hr": -8, "sbp": +15, "dbp": +8, "spo2": +1, "rr": -1},
    "υγρά": {"hr": -8, "sbp": +15, "dbp": +8, "spo2": +1, "rr": -1},
    
    # CPR
    "cpr": {"hr": 60, "sbp": 60, "dbp": 40, "spo2": 80, "rr": 12},  # Set absolute if in arrest
    "ανάνηψη": {"hr": 60, "sbp": 60, "dbp": 40, "spo2": 80, "rr": 12},
    "defibrillation": {"hr": 70, "sbp": 80, "dbp": 50, "spo2": 88, "rr": 14},
    "απινίδωση": {"hr": 70, "sbp": 80, "dbp": 50, "spo2": 88, "rr": 14},
}

# ─────────────────────────────────────────────────────────────────────────────
# DISEASE BASELINE - Starting vitals ranges per diagnosis (min, max)
# ─────────────────────────────────────────────────────────────────────────────
DISEASE_BASELINES: Dict[str, Dict] = {
    "stemi": {
        "hr": (88, 105), "sbp": (90, 110), "dbp": (55, 70),
        "spo2": (91, 95), "rr": (18, 22), "temp": (37.0, 37.5)
    },
    "nstemi": {
        "hr": (80, 100), "sbp": (100, 130), "dbp": (60, 80),
        "spo2": (92, 96), "rr": (16, 20), "temp": (36.8, 37.2)
    },
    "heart failure": {
        "hr": (95, 120), "sbp": (80, 110), "dbp": (50, 70),
        "spo2": (86, 92), "rr": (22, 28), "temp": (36.5, 37.0)
    },
    "sepsis": {
        "hr": (110, 135), "sbp": (75, 100), "dbp": (40, 60),
        "spo2": (88, 93), "rr": (22, 30), "temp": (38.5, 40.0)
    },
    "anaphylaxis": {
        "hr": (120, 150), "sbp": (60, 85), "dbp": (30, 50),
        "spo2": (82, 90), "rr": (24, 32), "temp": (37.0, 38.0)
    },
    "stroke": {
        "hr": (70, 95), "sbp": (160, 200), "dbp": (90, 110),
        "spo2": (90, 95), "rr": (16, 20), "temp": (37.0, 38.5)
    },
    "pneumonia": {
        "hr": (95, 115), "sbp": (100, 130), "dbp": (60, 80),
        "spo2": (84, 92), "rr": (24, 32), "temp": (38.5, 40.2)
    },
    "pulmonary embolism": {
        "hr": (100, 130), "sbp": (85, 110), "dbp": (50, 65),
        "spo2": (82, 90), "rr": (22, 28), "temp": (37.0, 37.8)
    },
    "cardiac arrest": {
        "hr": (0, 0), "sbp": (0, 0), "dbp": (0, 0), "spo2": (0, 0), "rr": (0, 0), "temp": (36.0, 37.0)
    },
    "default": {
        "hr": (88, 105), "sbp": (90, 120), "dbp": (55, 75),
        "spo2": (90, 94), "rr": (18, 22), "temp": (37.0, 38.0)
    }
}

# ─────────────────────────────────────────────────────────────────────────────
# GLOBAL SESSION STATE
# ─────────────────────────────────────────────────────────────────────────────
_current_vitals: Optional[Dict] = None
_current_diagnosis: Optional[str] = None
_current_seed: Optional[int] = None

def set_seed(seed: int):
    """Set the random seed for this simulation case to ensure reproducibility."""
    global _current_seed
    _current_seed = seed
    random.seed(seed)

def get_seed() -> int:
    return _current_seed if _current_seed is not None else 42

def reset_vitals():
    """Call when a new simulation begins."""
    global _current_vitals, _current_diagnosis
    _current_vitals = None
    _current_diagnosis = None

def get_current_vitals() -> Dict:
    """Returns the internal raw vitals dict for scoring evaluation."""
    return _current_vitals or {}

def initialize_vitals(diagnosis: str) -> Dict:
    """Set baseline vitals for a given diagnosis by sampling from defined ranges."""
    global _current_vitals, _current_diagnosis
    diag_lower = diagnosis.lower()
    baseline_ranges = None
    
    for key in DISEASE_BASELINES:
        if key in diag_lower:
            baseline_ranges = DISEASE_BASELINES[key]
            _current_diagnosis = key
            break
            
    if baseline_ranges is None:
        baseline_ranges = DISEASE_BASELINES["default"]
        _current_diagnosis = "default"
        
    # Sample from the ranges AFTER the seed has been set
    _current_vitals = {
        "hr": random.randint(baseline_ranges["hr"][0], baseline_ranges["hr"][1]),
        "sbp": random.randint(baseline_ranges["sbp"][0], baseline_ranges["sbp"][1]),
        "dbp": random.randint(baseline_ranges["dbp"][0], baseline_ranges["dbp"][1]),
        "spo2": random.randint(baseline_ranges["spo2"][0], baseline_ranges["spo2"][1]),
        "rr": random.randint(baseline_ranges["rr"][0], baseline_ranges["rr"][1]),
        "temp": round(random.uniform(baseline_ranges["temp"][0], baseline_ranges["temp"][1]), 1)
    }
    
    return get_vitals_payload()

def apply_drug(drug_name: str) -> Optional[Dict]:
    """Apply a drug effect to current vitals. Returns None if vitals not initialized."""
    global _current_vitals
    if _current_vitals is None:
        return None
    drug_lower = drug_name.lower()
    effect = None
    for key, val in DRUG_EFFECTS.items():
        if key in drug_lower or drug_lower in key:
            effect = val
            break
    if effect is None:
        return None
    # For CPR/defibrillation, set absolute values if in arrest
    is_arrest = _current_vitals.get("hr", 0) == 0
    cpr_drugs = ["cpr", "ανάνηψη", "defibrillation", "απινίδωση"]
    if is_arrest and any(d in drug_lower for d in cpr_drugs):
        _current_vitals["hr"] = effect.get("hr", 60)
        _current_vitals["sbp"] = effect.get("sbp", 60)
        _current_vitals["dbp"] = effect.get("dbp", 40)
        _current_vitals["spo2"] = effect.get("spo2", 80)
        _current_vitals["rr"] = effect.get("rr", 12)
    else:
        _current_vitals["hr"] = max(0, _current_vitals.get("hr", 70) + effect.get("hr", 0) + random.randint(-2, 2))
        _current_vitals["sbp"] = max(0, _current_vitals.get("sbp", 90) + effect.get("sbp", 0) + random.randint(-3, 3))
        _current_vitals["dbp"] = max(0, _current_vitals.get("dbp", 60) + effect.get("dbp", 0) + random.randint(-2, 2))
        _current_vitals["spo2"] = max(0, min(100, _current_vitals.get("spo2", 92) + effect.get("spo2", 0) + random.randint(-1, 1)))
        _current_vitals["rr"] = max(0, _current_vitals.get("rr", 18) + effect.get("rr", 0) + random.randint(-1, 1))
    return get_vitals_payload()

def get_current_vitals() -> Optional[Dict]:
    return _current_vitals

def get_vitals_payload() -> Optional[Dict]:
    """Convert internal state to a frontend-ready action payload."""
    if _current_vitals is None:
        return None
    v = _current_vitals
    hr = v.get("hr", 0)
    sbp = v.get("sbp", 0)
    dbp = v.get("dbp", 0)
    spo2 = v.get("spo2", 0)
    rr = v.get("rr", 0)
    temp = v.get("temp", 37.0)
    
    # Determine clinical status
    if hr == 0 and sbp == 0:
        status = "ARREST"
    elif sbp < 90 or hr > 130 or spo2 < 88:
        status = "CRITICAL"
    elif sbp < 110 or hr > 110 or spo2 < 93:
        status = "UNSTABLE"
    else:
        status = "STABLE"
    
    return {
        "type": "action",
        "data": {
            "action": "update_vitals",
            "vitals": {
                "hr": hr,
                "bp": f"{sbp}/{dbp}",
                "spo2": f"{spo2}%",
                "rr": rr,
                "temp": f"{temp}°C",
                "status": status
            },
            "text": f"[Vitals Updated] HR:{hr} BP:{sbp}/{dbp} SpO2:{spo2}% RR:{rr} Temp:{temp}°C | Status: {status}"
        }
    }

def detect_drug_in_text(text: str) -> Optional[str]:
    """Detect if a user is administering a drug in their message."""
    text_lower = text.lower()
    for drug_key in DRUG_EFFECTS:
        if drug_key in text_lower:
            return drug_key
    return None

def detect_diagnosis_in_text(text: str) -> Optional[str]:
    """Detect a diagnosis keyword in the bot's message for initialization."""
    text_lower = text.lower()
    for diag_key in DISEASE_BASELINES:
        if diag_key != "default" and diag_key in text_lower:
            return diag_key
    return None
