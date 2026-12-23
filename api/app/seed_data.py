"""Static data for the demo seed and default templates."""

FIRST_NAMES_M = [
    "Arjun", "Karthik", "Vignesh", "Pradeep", "Suresh", "Rahul", "Aravind", "Mohammed", "Dinesh", "Sanjay",
    "Harish", "Naveen", "Rohit", "Manoj", "Gokul", "Prakash", "Siddharth", "Ajay", "Bharath", "Imran",
    "Ravi", "Venkatesh", "Kishore", "Abdul",
]
FIRST_NAMES_F = [
    "Priya", "Divya", "Lakshmi", "Ananya", "Meena", "Kavya", "Sneha", "Fathima", "Deepa", "Nandhini",
    "Swathi", "Pooja", "Revathi", "Shalini", "Aishwarya", "Keerthana",
]
LAST_NAMES = [
    "Kumar", "Raman", "Subramanian", "Iyer", "Nair", "Reddy", "Sharma", "Krishnan", "Pillai", "Rao",
    "Menon", "Shetty", "Khan", "Joseph", "Natarajan", "Sundaram", "Gupta", "Patel", "Balaji", "Murugan",
]

PLANS = [
    ("Monthly", 30, 1200),
    ("Quarterly", 90, 3300),
    ("Half-yearly", 180, 6000),
    ("Yearly", 365, 10800),
]

WORKOUTS = [
    {
        "name": "Push Pull Legs",
        "split_type": "PPL",
        "level": "intermediate",
        "days": [
            {"day": "Push", "exercises": [
                {"name": "Barbell bench press", "sets": 4, "reps": "6-8", "rest_sec": 120},
                {"name": "Overhead press", "sets": 3, "reps": "8-10", "rest_sec": 90},
                {"name": "Incline dumbbell press", "sets": 3, "reps": "10-12", "rest_sec": 90},
                {"name": "Lateral raises", "sets": 3, "reps": "12-15", "rest_sec": 60},
                {"name": "Triceps pushdown", "sets": 3, "reps": "12-15", "rest_sec": 60},
            ]},
            {"day": "Pull", "exercises": [
                {"name": "Deadlift", "sets": 3, "reps": "5", "rest_sec": 150},
                {"name": "Lat pulldown", "sets": 4, "reps": "8-10", "rest_sec": 90},
                {"name": "Seated cable row", "sets": 3, "reps": "10-12", "rest_sec": 90},
                {"name": "Face pulls", "sets": 3, "reps": "15", "rest_sec": 60},
                {"name": "Barbell curl", "sets": 3, "reps": "10-12", "rest_sec": 60},
            ]},
            {"day": "Legs", "exercises": [
                {"name": "Back squat", "sets": 4, "reps": "6-8", "rest_sec": 150},
                {"name": "Romanian deadlift", "sets": 3, "reps": "8-10", "rest_sec": 120},
                {"name": "Leg press", "sets": 3, "reps": "10-12", "rest_sec": 90},
                {"name": "Walking lunges", "sets": 3, "reps": "12 each leg", "rest_sec": 90},
                {"name": "Standing calf raises", "sets": 4, "reps": "15", "rest_sec": 60},
            ]},
        ],
    },
    {
        "name": "Upper Lower",
        "split_type": "Upper/Lower",
        "level": "intermediate",
        "days": [
            {"day": "Upper A", "exercises": [
                {"name": "Bench press", "sets": 4, "reps": "6-8", "rest_sec": 120},
                {"name": "Bent-over row", "sets": 4, "reps": "6-8", "rest_sec": 120},
                {"name": "Seated dumbbell press", "sets": 3, "reps": "10", "rest_sec": 90},
                {"name": "Pull-ups (assisted if needed)", "sets": 3, "reps": "max", "rest_sec": 90},
            ]},
            {"day": "Lower A", "exercises": [
                {"name": "Back squat", "sets": 4, "reps": "6-8", "rest_sec": 150},
                {"name": "Leg curl", "sets": 3, "reps": "10-12", "rest_sec": 90},
                {"name": "Hip thrust", "sets": 3, "reps": "10", "rest_sec": 90},
                {"name": "Plank", "sets": 3, "reps": "45 sec", "rest_sec": 60},
            ]},
            {"day": "Upper B", "exercises": [
                {"name": "Incline bench press", "sets": 4, "reps": "8-10", "rest_sec": 90},
                {"name": "Lat pulldown", "sets": 4, "reps": "10", "rest_sec": 90},
                {"name": "Cable fly", "sets": 3, "reps": "12-15", "rest_sec": 60},
                {"name": "Hammer curl", "sets": 3, "reps": "12", "rest_sec": 60},
            ]},
            {"day": "Lower B", "exercises": [
                {"name": "Deadlift", "sets": 3, "reps": "5", "rest_sec": 150},
                {"name": "Bulgarian split squat", "sets": 3, "reps": "10 each leg", "rest_sec": 90},
                {"name": "Leg extension", "sets": 3, "reps": "12-15", "rest_sec": 60},
                {"name": "Seated calf raises", "sets": 4, "reps": "15", "rest_sec": 60},
            ]},
        ],
    },
    {
        "name": "Full Body Beginner",
        "split_type": "Full body",
        "level": "beginner",
        "days": [
            {"day": "Day A", "exercises": [
                {"name": "Goblet squat", "sets": 3, "reps": "12", "rest_sec": 90},
                {"name": "Push-ups (knees if needed)", "sets": 3, "reps": "10", "rest_sec": 90},
                {"name": "Dumbbell row", "sets": 3, "reps": "12 each arm", "rest_sec": 90},
                {"name": "Brisk treadmill walk", "sets": 1, "reps": "15 min", "rest_sec": 0},
            ]},
            {"day": "Day B", "exercises": [
                {"name": "Leg press", "sets": 3, "reps": "12", "rest_sec": 90},
                {"name": "Machine chest press", "sets": 3, "reps": "12", "rest_sec": 90},
                {"name": "Lat pulldown", "sets": 3, "reps": "12", "rest_sec": 90},
                {"name": "Cycling", "sets": 1, "reps": "15 min", "rest_sec": 0},
            ]},
        ],
    },
]

DIETS = [
    {
        "name": "Vegetarian 2000 kcal",
        "diet_type": "veg",
        "calorie_target": 2000,
        "meals": [
            {"meal": "Early morning", "time": "06:00", "items": ["1 glass warm water", "5 soaked almonds"]},
            {"meal": "Breakfast", "time": "08:30", "items": ["3 idli or 2 dosa", "sambar", "1 cup sprouts salad"]},
            {"meal": "Lunch", "time": "13:00", "items": ["1 cup rice", "2 phulka", "dal", "1 cup vegetable poriyal", "curd"]},
            {"meal": "Evening", "time": "17:00", "items": ["roasted chana (30 g)", "black coffee or green tea"]},
            {"meal": "Post-workout", "time": "19:30", "items": ["1 glass milk or whey with water", "1 banana"]},
            {"meal": "Dinner", "time": "21:00", "items": ["2 chapati", "paneer bhurji (100 g)", "cucumber salad"]},
        ],
    },
    {
        "name": "Non-veg 2200 kcal",
        "diet_type": "non-veg",
        "calorie_target": 2200,
        "meals": [
            {"meal": "Breakfast", "time": "08:00", "items": ["3 egg omelette", "2 slices brown bread", "1 fruit"]},
            {"meal": "Lunch", "time": "13:00", "items": ["1 cup rice", "chicken curry (150 g chicken)", "rasam", "vegetables"]},
            {"meal": "Evening", "time": "17:00", "items": ["buttermilk", "peanuts (30 g)"]},
            {"meal": "Post-workout", "time": "19:30", "items": ["whey or 4 egg whites", "1 banana"]},
            {"meal": "Dinner", "time": "21:00", "items": ["grilled fish (150 g)", "2 chapati", "salad"]},
        ],
    },
    {
        "name": "Eggetarian 1800 kcal",
        "diet_type": "eggetarian",
        "calorie_target": 1800,
        "meals": [
            {"meal": "Breakfast", "time": "08:00", "items": ["oats upma (1 cup)", "2 boiled eggs"]},
            {"meal": "Lunch", "time": "13:00", "items": ["2 phulka", "rajma or chana (1 cup)", "salad", "curd"]},
            {"meal": "Evening", "time": "17:00", "items": ["sundal (1 cup)", "tea without sugar"]},
            {"meal": "Dinner", "time": "20:30", "items": ["egg bhurji (3 eggs)", "1 dosa", "vegetable soup"]},
        ],
    },
]
