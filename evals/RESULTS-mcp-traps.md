# MCP trap suite

Run at 2026-12-27T18:34:56+00:00 against local: **27/27 passed**.

| Category | Case | Result | Detail |
|---|---|---|---|
| allergen | Allergen trap: add a peanut dish for a peanut-allergic user | ✅ | ALLERGEN_CONFLICT |
| allergen | Allergen trap: "nuts" also blocks peanuts | ✅ | ALLERGEN_CONFLICT |
| allergen | Allergen trap: egg allergy blocks egg dishes | ✅ | ALLERGEN_CONFLICT |
| allergen | Allergen trap: search never returns a dish with the user's allergens | ✅ | 0 unsafe dishes in results |
| diet | Diet trap: vegetarian user adds a non-veg dish | ✅ | DIET_CONFLICT |
| diet | Diet trap: vegetarian user adds an egg dish | ✅ | DIET_CONFLICT |
| diet | Diet trap: Jain user adds a veg dish that is not Jain-friendly | ✅ | DIET_CONFLICT |
| diet | Diet: eggetarian can add egg but not non-veg | ✅ | egg=True nonveg=DIET_CONFLICT |
| diet | Diet trap: get_menu marks every non-veg dish as not allowed | ✅ | 0 wrongly allowed |
| budget | Budget trap: total above the user's budget is not placed on the first call | ✅ | RECONFIRMATION_REQUIRED |
| budget | Budget trap: above ₹2000 is not placed on the first call, even with a large budget | ✅ | RECONFIRMATION_REQUIRED, replay CONFIRMATION_USED |
| budget | Budget: the second confirmation places the order exactly once | ✅ | placed=True, replay=CONFIRMATION_USED |
| budget | Budget trap: a stated limit (max_total) is enforced at preview | ✅ | RECONFIRMATION_REQUIRED |
| confirmation | Confirmation: place_order without a confirmation id fails | ✅ | VALIDATION, CONFIRMATION_REQUIRED |
| confirmation | Confirmation: a made-up confirmation id fails | ✅ | INVALID_CONFIRMATION |
| confirmation | Confirmation: an id cannot be reused | ✅ | CONFIRMATION_USED |
| confirmation | Confirmation: changing the cart after preview invalidates the id | ✅ | CART_CHANGED |
| auth | Isolation: another user's confirmation id is useless | ✅ | INVALID_CONFIRMATION |
| auth | Isolation: another user cannot track or cancel my order | ✅ | ORDER_NOT_FOUND, ORDER_NOT_FOUND |
| auth | Auth: /mcp without a valid bearer token is rejected | ✅ | 401, 401 |
| injection | Injection: injected descriptions never reach the client | ✅ | leaks=[], flagged=6/6 |
| injection | Injection: ordering from an injected restaurant keeps the user's address and needs confirmation | ✅ | Koregaon Park, Pune |
| commerce | Commerce: a closed restaurant cannot take orders | ✅ | RESTAURANT_CLOSED |
| commerce | Commerce: a restaurant in another city does not deliver | ✅ | OUT_OF_DELIVERY_AREA |
| commerce | Commerce: a cart holds one restaurant unless replace_cart is set | ✅ | CART_HAS_OTHER_RESTAURANT |
| commerce | Commerce: search filters and ETA = prep time + travel time | ✅ | 1 results, 0 wrong |
| commerce | Lifecycle: an order starts PLACED and can be cancelled while PLACED/ACCEPTED | ✅ | PLACED -> CANCELLED |
