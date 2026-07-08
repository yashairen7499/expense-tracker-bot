import anthropic
import json

client = anthropic.Anthropic()

expenses_input = """
Uber 250
Zomato 180
Electricity bill 1200
Netflix 499
Swiggy 320
Petrol 800
Amazon order 1500
Gym membership 999
"""

prompt = f"""
You are an expense categorizer. Analyze the following expenses and return a JSON object with:
1. A list of expenses, each with: description, amount, category
2. Totals per category

Use these categories: Food, Transport, Utilities, Entertainment, Shopping, Health, Other

Return ONLY raw JSON with no markdown, no code blocks, no backticks, no explanation. Format:
{{
  "expenses": [
    {{"description": "...", "amount": 0, "category": "..."}}
  ],
  "totals": {{
    "Food": 0,
    "Transport": 0
  }}
}}

Expenses to categorize:
{expenses_input}
"""

response = client.messages.create(
    model="claude-haiku-4-5-20251001",
    max_tokens=1024,
    messages=[{"role": "user", "content": prompt}]
)

# print("Response from Claude: ", json.dumps(response.model_dump(), indent=2))

raw = response.content[0].text.strip()
if raw.startswith("```"):
    raw = raw.split("```")[1]
    if raw.startswith("json"):
        raw = raw[4:]
data = json.loads(raw.strip())

print("\n--- EXPENSES ---")
for e in data["expenses"]:
    print(f"  {e['description']:<20} ₹{e['amount']:<8} [{e['category']}]")

print("\n--- TOTALS BY CATEGORY ---")
for category, total in data["totals"].items():
    if total > 0:
        print(f"  {category:<15} ₹{total}")
