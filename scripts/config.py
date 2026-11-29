"""RaktSetu - every business rule the synthetic data is generated from, in one place.

The blood centres, hospitals, donors and patients are fictional. Locations are real towns in
western Maharashtra so distances between centres are realistic. Rates (blood-group mix, deferral,
infection-marker positivity, shelf lives, seasonality) follow typical published Indian figures and
standard blood-bank practice; they are documented here so every number in the dashboards can be
traced back to a rule.
"""
from datetime import date, timedelta

SEED = 2026
START = date(2024, 12, 1)      # first day of the analysis window (a Sunday)
END = date(2026, 11, 28)       # last day (a Saturday) -> exactly 104 weeks
WARMUP_DAYS = 0                # opening stock is created instead of a warm-up period

# ---------------------------------------------------------------- blood groups
GROUPS = ["O+", "B+", "A+", "AB+", "O-", "B-", "A-", "AB-"]
GROUP_SHARE = [0.355, 0.325, 0.215, 0.070, 0.013, 0.011, 0.008, 0.003]   # India, approx.

# red cells / whole blood: recipient -> donor groups it can receive, best first
RBC_COMPAT = {
    "O-": ["O-"],
    "O+": ["O+", "O-"],
    "A-": ["A-", "O-"],
    "A+": ["A+", "A-", "O+", "O-"],
    "B-": ["B-", "O-"],
    "B+": ["B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "B+", "A-", "B-", "O+", "O-"],
}
# plasma: the rule is reversed (AB plasma is universal)
def _abo(g):
    return g[:-1]

PLASMA_ABO = {"O": ["O", "A", "B", "AB"], "A": ["A", "AB"], "B": ["B", "AB"], "AB": ["AB"]}
FFP_COMPAT = {g: [d for d in GROUPS if d == g] + [d for d in GROUPS if d != g and _abo(d) in PLASMA_ABO[_abo(g)]]
              for g in GROUPS}
# platelets: ABO-identical first, then same Rh, then anything (accepted practice when short)
PLT_COMPAT = {g: [g] + [d for d in GROUPS if d != g and d[-1] == g[-1]] + [d for d in GROUPS if d[-1] != g[-1]]
              for g in GROUPS}
COMPAT = {"PRBC": RBC_COMPAT, "WB": RBC_COMPAT, "FFP": FFP_COMPAT, "PLT": PLT_COMPAT}

# ---------------------------------------------------------------- components
COMPONENTS = {
    #        name                               shelf life (days)  storage
    "PRBC": ("Packed Red Blood Cells",           42, "2-6 °C"),   # 35 with CPDA-1 bags, 42 with SAGM
    "FFP":  ("Fresh Frozen Plasma",             365, "-30 °C or colder"),
    "PLT":  ("Platelet Concentrate (RDP)",        5, "20-24 °C, agitated"),
    "WB":   ("Whole Blood",                      35, "2-6 °C"),
}
CPDA_SHELF = 35
# processing cost per unit in rupees (assumed, close to the government ceiling charges) - used to value wastage
PROCESSING_COST = {"PRBC": 1550, "FFP": 400, "PLT": 400, "WB": 1550}

# ---------------------------------------------------------------- blood centres
# walkin = mean walk-in donors per day; camps = mean camps per month (before seasonality)
BANKS = [
    dict(bank_id="PUN-C", bank_name="Pune Central Blood Centre", city="Pune", area="Shivajinagar", district="Pune",
         lat=18.5308, lon=73.8475, ownership="Government", component_lab=True, platelet_lab=True, sagm=True,
         walkin=20, camps=8.0),
    dict(bank_id="PUN-H", bank_name="Hadapsar Seva Blood Centre", city="Pune", area="Hadapsar", district="Pune",
         lat=18.5089, lon=73.9260, ownership="Charitable trust", component_lab=True, platelet_lab=True, sagm=True,
         walkin=11, camps=5.0),
    dict(bank_id="PCMC", bank_name="Pimpri-Chinchwad Municipal Blood Centre", city="Pimpri-Chinchwad", area="Pimpri",
         district="Pune", lat=18.6298, lon=73.7997, ownership="Municipal", component_lab=True, platelet_lab=True,
         sagm=False, walkin=12, camps=6.0),
    dict(bank_id="BAR", bank_name="Baramati Rural Blood Centre", city="Baramati", area="Baramati", district="Pune",
         lat=18.1514, lon=74.5815, ownership="Charitable trust", component_lab=False, platelet_lab=False, sagm=False,
         walkin=4, camps=2.0),
    dict(bank_id="KOP", bank_name="Kolhapur District Blood Centre", city="Kolhapur", area="CPR Chowk",
         district="Kolhapur", lat=16.7050, lon=74.2433, ownership="Government", component_lab=True, platelet_lab=True,
         sagm=True, walkin=13, camps=6.5),
    dict(bank_id="ICH", bank_name="Ichalkaranji Textile City Blood Centre", city="Ichalkaranji", area="Ichalkaranji",
         district="Kolhapur", lat=16.6910, lon=74.4605, ownership="Charitable trust", component_lab=False,
         platelet_lab=False, sagm=False, walkin=4, camps=2.5),
    dict(bank_id="SAN", bank_name="Sangli-Miraj Blood Centre", city="Sangli", area="Miraj Road", district="Sangli",
         lat=16.8524, lon=74.5815, ownership="Charitable trust", component_lab=True, platelet_lab=True, sagm=False,
         walkin=9, camps=4.0),
    dict(bank_id="SAT", bank_name="Satara Civil Blood Centre", city="Satara", area="Civil Hospital", district="Satara",
         lat=17.6805, lon=74.0183, ownership="Government", component_lab=True, platelet_lab=False, sagm=False,
         walkin=7, camps=3.5),
    dict(bank_id="KAR", bank_name="Karad Krishna Valley Blood Centre", city="Karad", area="Karad", district="Satara",
         lat=17.2890, lon=74.1818, ownership="Hospital-based (private)", component_lab=False, platelet_lab=False,
         sagm=False, walkin=4, camps=1.5),
    dict(bank_id="SOL", bank_name="Solapur Siddheshwar Blood Centre", city="Solapur", area="Railway Lines",
         district="Solapur", lat=17.6599, lon=75.9064, ownership="Government", component_lab=True, platelet_lab=True,
         sagm=False, walkin=9, camps=4.0),
]

# hospitals served by each centre: (name suffix, ownership, beds, thalassaemia day-care, oncology)
HOSPITAL_TEMPLATES = [
    ("General Hospital", "Government", 420, True, False),
    ("Multispeciality Hospital", "Private", 250, False, True),
    ("Maternity & Child Hospital", "Trust", 120, False, False),
    ("Trauma & Ortho Centre", "Private", 90, False, False),
    ("Cancer & Research Hospital", "Trust", 150, False, True),
]
# how many of the templates each centre gets (bigger centres serve more hospitals)
HOSPITALS_PER_BANK = {"PUN-C": 5, "PUN-H": 4, "PCMC": 5, "BAR": 3, "KOP": 5, "ICH": 3, "SAN": 4, "SAT": 4, "KAR": 3,
                      "SOL": 4}

# ---------------------------------------------------------------- donors
MALE_SHARE = 0.89                       # Indian donor pools are ~90 % male
DONATION_GAP = {"M": 90, "F": 120}      # minimum days between whole-blood donations
DEFERRAL = {"M": 0.035, "F": 0.15}      # mostly low haemoglobin
DEFERRAL_REASONS = [("Low haemoglobin", 0.62), ("Low weight", 0.10), ("High/low blood pressure", 0.10),
                    ("Recent illness / medication", 0.12), ("Recent tattoo / piercing", 0.06)]
# infection-marker positivity on screening (voluntary donors); replacement donors x REPLACEMENT_TTI_X
TTI = [("HBV", 0.0080), ("HCV", 0.0025), ("Syphilis", 0.0030), ("HIV", 0.0012), ("Malaria", 0.0006)]
REPLACEMENT_TTI_X = 2.2
QUALITY_DISCARD = {"PRBC": 0.006, "FFP": 0.015, "PLT": 0.020, "WB": 0.006}   # leaks, lipaemic, under-volume
# share of walk-in donors who are 'replacement' donors (relatives of a patient) by centre ownership
REPLACEMENT_SHARE = {"Government": 0.15, "Municipal": 0.18, "Charitable trust": 0.25,
                     "Hospital-based (private)": 0.45}
# chance that a walk-in/camp slot is filled by a returning donor (if one is eligible and willing)
REPEAT_TRY = {"Walk-in": 0.60, "Camp": 0.45, "Replacement": 0.04}
# base willingness to come back, by how the donor was first recruited
LOYALTY = {"Walk-in": 0.55, "Corporate / IT park": 0.45, "College": 0.28, "Religious / festival": 0.36,
           "Political / social group": 0.24, "Housing society": 0.42, "Government office": 0.40,
           "Replacement": 0.10}

# ---------------------------------------------------------------- camps
CAMP_TYPES = {  # share of camps, (min, max) registered donors
    "College": (0.24, 55, 150),
    "Corporate / IT park": (0.18, 35, 110),
    "Religious / festival": (0.17, 70, 240),
    "Political / social group": (0.11, 90, 380),
    "Housing society": (0.18, 20, 60),
    "Government office": (0.12, 25, 70),
}
# month multiplier for number of camps: summer holidays (Apr-Jun) and Diwali (Oct-Nov) are lean,
# Shivaji Jayanti (Feb), Independence Day (Aug) and Ganeshotsav (Sep) are busy
CAMP_SEASON = {1: 1.20, 2: 1.35, 3: 1.05, 4: 0.80, 5: 0.60, 6: 0.65, 7: 0.85, 8: 1.35, 9: 1.30, 10: 0.80,
               11: 0.65, 12: 1.00}
WALKIN_SEASON = {1: 1.05, 2: 1.05, 3: 1.0, 4: 0.92, 5: 0.85, 6: 0.88, 7: 0.95, 8: 1.05, 9: 1.05, 10: 0.95,
                 11: 0.90, 12: 1.0}
COLLEGE_CLOSED = {5, 6}                 # no college camps in May-June
TRIPLE_BAG = {"Walk-in": 0.80, "Camp": 0.62}     # triple bag -> platelets possible
PLATELET_PREP = {"Walk-in": 0.90, "Camp": 0.45}  # platelets need processing within 6 h of collection

# ---------------------------------------------------------------- demand (requests from hospitals)
# requests per 100 beds per day, and the components each request asks for: (component, P(line), (min, max) units)
CATEGORIES = {
    "Trauma / accident": (0.32, 0.85, [("RBC", 1.00, (2, 4)), ("FFP", 0.55, (2, 3)), ("PLT", 0.15, (4, 6))]),
    "Surgery": (0.40, 0.10, [("RBC", 1.00, (1, 2)), ("FFP", 0.30, (1, 2))]),
    "Obstetric / maternity": (0.30, 0.55, [("RBC", 1.00, (1, 3)), ("FFP", 0.40, (2, 3)), ("PLT", 0.08, (4, 4))]),
    "Oncology": (0.12, 0.15, [("RBC", 0.70, (1, 2)), ("PLT", 0.60, (4, 6))]),
    "Medical / anaemia": (0.30, 0.25, [("RBC", 1.00, (1, 2))]),
    "Dengue": (0.050, 0.60, [("PLT", 1.00, (4, 8)), ("RBC", 0.05, (1, 1))]),
}
CATEGORY_SEASON = {
    "Trauma / accident": {6: 1.15, 7: 1.20, 8: 1.20, 9: 1.15, 10: 1.10, 11: 1.05},
    "Surgery": {5: 0.90, 10: 0.85, 11: 0.80, 12: 0.95},
    "Dengue": {1: 0.25, 2: 0.20, 3: 0.20, 4: 0.20, 5: 0.25, 6: 0.30, 7: 0.80, 8: 1.80, 9: 3.40, 10: 3.80,
               11: 2.20, 12: 0.60},
}
DENGUE_YEAR = {2024: 1.0, 2025: 1.0, 2026: 1.35}   # 2026 was a worse dengue season
DEMAND_GROWTH = 0.06                                 # +6 % a year
SUNDAY_ROUTINE = 0.30                                # planned surgery mostly stops on Sundays
# demand size of each centre's catchment (hospital activity), relative to its bed count
BANK_DEMAND = {"PUN-C": 1.36, "PUN-H": 1.05, "PCMC": 1.08, "BAR": 0.91, "KOP": 1.15, "ICH": 0.99, "SAN": 0.83,
               "SAT": 0.73, "KAR": 0.98, "SOL": 0.89}
DEMAND_SCALE = 0.84                                   # global calibration knob

# thalassaemia: patients registered at day-care hospitals, transfused every 21-30 days
THAL_PATIENTS_PER_DAYCARE = 34

# ---------------------------------------------------------------- operations
EMERGENCY_TAT = (40, 15)       # minutes, mean / sd, when issued from own stock
ROUTINE_TAT = (210, 70)
ROAD_KMPH = 40
ASIS_TRANSFER_P = 0.55         # chance a phone call finds another centre in the district willing to send units
SMART_TRANSFER_P = 0.90
SMART_RADIUS_KM = 260
# smart policy: nightly rebalancing of units close to expiry
REBALANCE = {"PLT": dict(expiring_within=2, donor_cover=2.0, receiver_cover=1.0),
             "PRBC": dict(expiring_within=7, donor_cover=9.0, receiver_cover=3.0),
             "WB": dict(expiring_within=7, donor_cover=9.0, receiver_cover=3.0)}


def daterange(a=START, b=END):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)
