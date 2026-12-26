"""Emergency NLP classification baseline using Scikit-learn TF-IDF + Logistic Regression.

IMPORTANT DISCLOSURE:
This model is trained on a curated MVP seed corpus of emergency descriptions covering
9 operational categories. It is NOT claimed to be trained on a certified government
disaster dataset. All predictions are recommendations requiring human verification.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

CATEGORIES = [
    "flooding",
    "medical_emergency",
    "trapped_person",
    "fire",
    "infrastructure_damage",
    "food_shortage",
    "water_shortage",
    "road_blockage",
    "other",
]

# Curated transparent training examples per operational category
TRAINING_CORPUS: List[Tuple[str, str]] = [
    # flooding
    ("River embankment breached and flood water entered ground floor houses rapidly", "flooding"),
    ("Severe waterlogging up to waist deep across the main street and residential colony", "flooding"),
    ("Brahmaputra water rising fast submerging fields village huts and low lying areas", "flooding"),
    ("Flash flood swept through the lane homes inundated families moved to rooftops", "flooding"),
    ("Continuous heavy rain caused drain overflow and ankle to chest deep flooding", "flooding"),
    ("Riverbank overflow flooded market area boats needed for evacuation", "flooding"),
    ("Storm surge and monsoon flood submerged entire ward power cut", "flooding"),
    ("Basement and ground floor flooded with muddy river water rising every hour", "flooding"),
    # medical_emergency
    ("Elderly diabetic patient needs urgent insulin and ambulance transfer immediately", "medical_emergency"),
    ("Pregnant woman in active labor stranded without medical help or clinic access", "medical_emergency"),
    ("Several injured villagers bleeding with fractures need emergency first aid and doctor", "medical_emergency"),
    ("High fever and dehydration outbreak among children in flood relief camp", "medical_emergency"),
    ("Snakebite victim requires immediate antivenom and hospital evacuation", "medical_emergency"),
    ("Chest pain cardiac emergency elderly man needs oxygen cylinder urgently", "medical_emergency"),
    ("Child fell into debris severe head injury unconscious requesting paramedics", "medical_emergency"),
    ("Dialysis patient cut off from hospital urgent medical evacuation needed", "medical_emergency"),
    # trapped_person
    ("Five family members trapped on rooftop surrounded by fast moving water", "trapped_person"),
    ("Two children and elderly grandmother stranded inside flooded house door jammed", "trapped_person"),
    ("Workers trapped under collapsed concrete wall crying for help need rescue team", "trapped_person"),
    ("Family stuck on second floor terrace rising water cannot swim out", "trapped_person"),
    ("People stranded on isolated island sandbar cut off by strong river current", "trapped_person"),
    ("Residents locked in flooded building attic waving flashlight for boat rescue", "trapped_person"),
    ("Landslide debris buried entrance four people trapped inside hut alive", "trapped_person"),
    ("Bus stranded in deep flood channel passengers trapped inside needing evacuation", "trapped_person"),
    # fire
    ("Short circuit triggered electrical fire spreading quickly in market stalls", "fire"),
    ("Forest fire and thick black smoke moving toward hillside houses", "fire"),
    ("LPG cylinder blast caused house fire flames visible from main road", "fire"),
    ("Transformer exploded sparking dry grass fire near fuel storage depot", "fire"),
    ("Warehouse burning intensely toxic smoke residents coughing need fire tender", "fire"),
    ("Wildfire active hotspot near village boundary burning bamboo groves", "fire"),
    ("Kitchen fire spread to thatched roof neighbors trying to contain with buckets", "fire"),
    # infrastructure_damage
    ("Concrete bridge pillar cracked and tilted unsafe for vehicles or pedestrians", "infrastructure_damage"),
    ("High tension power pole fallen across street live electrical wires sparking", "infrastructure_damage"),
    ("River embankment wall partially collapsed leaking heavily near settlement", "infrastructure_damage"),
    ("Mobile tower bent and snapped complete communication outage in panchayat", "infrastructure_damage"),
    ("Primary school building roof collapsed during storm wall cracks widening", "infrastructure_damage"),
    ("Water supply pipeline ruptured completely muddy contamination in line", "infrastructure_damage"),
    ("Substation flooded transformer submerged whole district without electricity", "infrastructure_damage"),
    ("Retaining wall gave way damaging adjacent house foundation", "infrastructure_damage"),
    # food_shortage
    ("Relief camp ran out of rice dal and dry ration for eighty displaced people", "food_shortage"),
    ("Isolated village has had no food supply for three days children hungry", "food_shortage"),
    ("Need baby milk formula biscuits and cooked meals urgently for stranded families", "food_shortage"),
    ("Grocery shops submerged zero food stock remaining in entire ward", "food_shortage"),
    ("Community kitchen exhausted grains vegetables and cooking gas for evacuees", "food_shortage"),
    ("Elderly shelter residents requesting food packets and nutrition rations", "food_shortage"),
    # water_shortage
    ("No clean drinking water available all hand pumps submerged in dirty flood water", "water_shortage"),
    ("Urgent need for drinking water bottles chlorine tablets and water purifier", "water_shortage"),
    ("Severe potable water shortage camp tank empty people sick from muddy water", "water_shortage"),
    ("Borewell contaminated by sewage overflow requesting safe water tanker", "water_shortage"),
    ("Hundred families without clean drinking water for over 36 hours", "water_shortage"),
    ("Dehydration risk high need oral rehydration salts and bottled drinking water", "water_shortage"),
    # road_blockage
    ("Highway completely blocked by fallen banyan trees and electricity poles", "road_blockage"),
    ("Landslide mud and boulders shut down only access road to uphill villages", "road_blockage"),
    ("Approach road to bridge washed away ambulances cannot pass through", "road_blockage"),
    ("Main arterial road impassable submerged deep mud and debris blocking traffic", "road_blockage"),
    ("Culvert washed out leaving deep crater road closed in both directions", "road_blockage"),
    ("Fallen retaining stones obstructing narrow lane rescue vehicles unable to enter", "road_blockage"),
    # other
    ("Requesting information about missing pet and shelter opening hours", "other"),
    ("Volunteer group offering spare tarpaulins and boats to coordinate with officials", "other"),
    ("Temporary street light out near bus stand requesting routine check", "other"),
    ("General inquiry about relief registration documents and helpline number", "other"),
    ("Minor fence damage reported in backyard no injuries or urgent threat", "other"),
    ("Asking whether school classes will resume tomorrow morning", "other"),
]

MODEL_NAME = "baseline_tfidf_logreg_v1 (curated MVP corpus)"


class EmergencyClassifier:
    def __init__(self) -> None:
        texts = [t for t, _ in TRAINING_CORPUS]
        labels = [lbl for _, lbl in TRAINING_CORPUS]
        self.pipeline = Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")),
                ("clf", LogisticRegression(max_iter=1000, C=2.2, class_weight="balanced")),
            ]
        )
        self.pipeline.fit(texts, labels)
        self.classes: List[str] = list(self.pipeline.classes_)

    def predict(
        self,
        text: str,
        reported_category: str = "",
        anyone_trapped: bool = False,
        medical_required: bool = False,
    ) -> Dict:
        combined_text = f"{text} {reported_category.replace('_', ' ')}".strip()
        probs = self.pipeline.predict_proba([combined_text])[0]
        ranked = sorted(
            [
                {"category": cls, "confidence": round(float(prob), 4)}
                for cls, prob in zip(self.classes, probs)
            ],
            key=lambda x: x["confidence"],
            reverse=True,
        )

        # Gentle structured-signal boost only if user explicitly checked boolean emergency flags
        # while keeping raw probability transparent.
        top_cat = ranked[0]["category"]
        top_conf = ranked[0]["confidence"]
        if anyone_trapped and top_conf < 0.45:
            top_cat = "trapped_person"
            top_conf = max(top_conf, 0.52)
        elif medical_required and top_conf < 0.40:
            top_cat = "medical_emergency"
            top_conf = max(top_conf, 0.48)

        return {
            "predicted_category": top_cat,
            "category_confidence": round(float(top_conf), 4),
            "top_categories": ranked[:3],
            "model_name": MODEL_NAME,
        }


classifier = EmergencyClassifier()
