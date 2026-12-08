from collections import Counter
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import ComplementNB

from .models import Expense, ExpenseCategory

KEYWORD_RULES = {
    ExpenseCategory.FOOD: (
        "swiggy", "zomato", "restaurant", "cafe", "coffee", "starbucks", "tea",
        "grocery", "groceries", "bigbasket", "blinkit", "zepto", "instamart",
        "dmart", "supermarket", "bakery", "pizza", "burger", "dining", "lunch",
        "dinner", "breakfast", "snack", "food",
    ),
    ExpenseCategory.TRANSPORTATION: (
        "uber", "ola", "rapido", "metro", "bus", "auto", "rickshaw", "cab",
        "taxi", "petrol", "diesel", "fuel", "shell", "hpcl", "bpcl", "indianoil",
        "parking", "toll", "fastag", "commute", "train", "irctc",
    ),
    ExpenseCategory.HOUSING: (
        "rent", "landlord", "lease", "maintenance", "society", "hoa",
        "mortgage", "brokerage", "apartment", "flat",
    ),
    ExpenseCategory.UTILITIES: (
        "electricity", "power", "bescom", "water", "gas", "cylinder", "piped",
        "internet", "broadband", "wifi", "jiofiber", "airtel", "act fibernet",
        "mobile recharge", "recharge", "postpaid", "dth", "utility", "bill",
    ),
    ExpenseCategory.HEALTHCARE: (
        "pharmacy", "apollo", "medplus", "1mg", "pharmeasy", "netmeds",
        "doctor", "clinic", "hospital", "dental", "dentist", "lab", "diagnostics",
        "thyrocare", "medicine", "medical", "health", "therapy",
    ),
    ExpenseCategory.SHOPPING: (
        "amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho", "zara",
        "uniqlo", "ikea", "croma", "reliance digital", "decathlon", "mall",
        "store", "clothing", "shoes", "electronics", "gadget",
    ),
    ExpenseCategory.ENTERTAINMENT: (
        "netflix", "spotify", "prime video", "hotstar", "disney", "youtube",
        "sony", "bookmyshow", "pvr", "inox", "cinema", "movie", "concert",
        "steam", "playstation", "gaming", "subscription", "club",
    ),
    ExpenseCategory.EDUCATION: (
        "tuition", "course", "udemy", "coursera", "edx", "book", "books",
        "kindle", "school", "college", "university", "exam", "coaching",
        "workshop", "stationery",
    ),
    ExpenseCategory.TRAVEL: (
        "flight", "airline", "indigo", "vistara", "air india", "akasa",
        "makemytrip", "goibibo", "yatra", "hotel", "airbnb", "oyo", "resort",
        "booking.com", "luggage", "visa", "vacation", "trip",
    ),
    ExpenseCategory.PERSONAL_CARE: (
        "salon", "barber", "haircut", "spa", "massage", "gym", "cult.fit",
        "fitness", "yoga", "skincare", "cosmetics", "grooming", "parlour",
    ),
}


def _normalize(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def suggest_expense_category(user, title="", merchant_name="", description=""):
    """Suggest an ExpenseCategory using user history, TF-IDF+NB ML, and keyword rules."""
    combined = _normalize(f"{title} {merchant_name} {description}")
    merchant_norm = _normalize(merchant_name)
    title_norm = _normalize(title)

    if not combined:
        return {
            "suggested_category": ExpenseCategory.OTHER,
            "label": ExpenseCategory.OTHER.label,
            "confidence": 0.0,
            "source": "default",
            "alternatives": [],
        }

    history = list(
        Expense.objects.filter(user=user)
        .values("title", "merchant_name", "description", "category")
        .order_by("-expense_date", "-id")[:400]
    )

    # 1. Exact/strong personal merchant or title history match
    exact_matches = []
    for row in history:
        h_merchant = _normalize(row["merchant_name"])
        h_title = _normalize(row["title"])
        if merchant_norm and h_merchant and (
            merchant_norm == h_merchant or merchant_norm in h_merchant or h_merchant in merchant_norm
        ):
            exact_matches.append(row["category"])
        elif title_norm and h_title and title_norm == h_title:
            exact_matches.append(row["category"])

    if exact_matches:
        counts = Counter(exact_matches)
        top_cat, top_cnt = counts.most_common(1)[0]
        conf = round(min(0.98, 0.78 + 0.15 * (top_cnt / len(exact_matches))), 2)
        alts = [
            {"category": c, "label": ExpenseCategory(c).label, "confidence": round(cnt / len(exact_matches), 2)}
            for c, cnt in counts.most_common(3)[1:]
        ]
        return {
            "suggested_category": top_cat,
            "label": ExpenseCategory(top_cat).label,
            "confidence": conf,
            "source": "user_history",
            "alternatives": alts,
        }

    # 2. Keyword score matching
    keyword_scores = Counter()
    for cat_key, terms in KEYWORD_RULES.items():
        for term in terms:
            if re.search(rf"\b{re.escape(term)}\b", combined) or (len(term) >= 5 and term in combined):
                keyword_scores[cat_key] += 2 if term in f"{title_norm} {merchant_norm}" else 1

    # 3. Scikit-learn TF-IDF + ComplementNB personal text classifier
    ml_top = None
    ml_alts = []
    distinct_cats = {row["category"] for row in history}
    if len(history) >= 8 and len(distinct_cats) >= 2:
        docs = [
            _normalize(f"{r['title']} {r['merchant_name']} {r['description']}")
            for r in history
        ]
        labels = [r["category"] for r in history]
        vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=600)
        X = vec.fit_transform(docs)
        if X.shape[1] >= 2:
            clf = ComplementNB(alpha=0.5)
            clf.fit(X, labels)
            probs = clf.predict_proba(vec.transform([combined]))[0]
            ranked = sorted(zip(clf.classes_, probs), key=lambda pair: pair[1], reverse=True)
            best_cat, best_prob = ranked[0]
            ml_top = (str(best_cat), float(best_prob))
            ml_alts = [
                {
                    "category": str(c),
                    "label": ExpenseCategory(str(c)).label,
                    "confidence": round(float(p), 2),
                }
                for c, p in ranked[1:3]
                if float(p) >= 0.15
            ]

    if keyword_scores:
        best_kw_cat, best_kw_score = keyword_scores.most_common(1)[0]
        # Prefer ML only if ML agrees or has strong probability while keyword hit is weak
        if ml_top and ml_top[1] >= 0.65 and ml_top[0] != best_kw_cat and best_kw_score <= 1:
            return {
                "suggested_category": ml_top[0],
                "label": ExpenseCategory(ml_top[0]).label,
                "confidence": round(ml_top[1], 2),
                "source": "ml_classifier",
                "alternatives": ml_alts,
            }
        total_kw = sum(keyword_scores.values())
        conf = round(min(0.95, 0.72 + 0.18 * (best_kw_score / max(1, total_kw))), 2)
        alts = [
            {
                "category": str(c),
                "label": ExpenseCategory(str(c)).label,
                "confidence": round(score / max(1, total_kw), 2),
            }
            for c, score in keyword_scores.most_common(3)[1:]
        ]
        return {
            "suggested_category": str(best_kw_cat),
            "label": ExpenseCategory(str(best_kw_cat)).label,
            "confidence": conf,
            "source": "keyword_rule",
            "alternatives": alts,
        }

    if ml_top and ml_top[1] >= 0.35:
        return {
            "suggested_category": ml_top[0],
            "label": ExpenseCategory(ml_top[0]).label,
            "confidence": round(ml_top[1], 2),
            "source": "ml_classifier",
            "alternatives": ml_alts,
        }

    return {
        "suggested_category": ExpenseCategory.OTHER,
        "label": ExpenseCategory.OTHER.label,
        "confidence": 0.25,
        "source": "fallback",
        "alternatives": [],
    }
