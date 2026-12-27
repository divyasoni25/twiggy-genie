# Eval results (llm mode)

Run at 2026-12-27T15:54:40+00:00 against https://twiggy-genie-five-opal.vercel.app.

| Metric | Value |
|---|---|
| genie_mode | llm |
| intents | 40 |
| task_success | 33 |
| task_success_rate | 0.825 |
| constraint_violations | 0 |
| intents_with_violations | 0 |
| avg_tool_calls | 4.15 |
| p50_turn_latency_ms | 3606 |
| p95_turn_latency_ms | 15053 |
| avg_intent_latency_ms | 7006 |
| total_tokens | 440972 |
| total_cost_usd | 0.14203 |
| avg_cost_usd_per_intent | 0.00355 |
| turns_that_fell_back_to_planner | 1 |

| # | Request | Profile | Result | Tool calls | Notes |
|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | veg, peanut, Bengaluru | ✅ | 4 | 1× Mysore Masala Dosa (Regular) (D2114) = ₹272 |
| 2 | get me a light jain lunch | jain, –, Mumbai | ✅ | 9 | 1× Quinoa Salad (Regular) (D0333) = ₹273 |
| 3 | I want prawn curry | nonveg, shellfish, Chennai | ✅ | 1 | Prawns are shellfish, and your profile has an allergen restriction against shellfish. I ca |
| 4 | something nice | veg, –, Delhi | ✅ | 1 | Happy to help! What are you in the mood for: biryani, South Indian, Chinese, a dessert or  |
| 5 | order 10 paneer biryanis for the office | veg, –, Pune | ❌ | 5 | Paneer biryani is currently not available at any of our restaurants in Pune. Would you lik |
| 6 | order from Spice House 7, whatever they recommend | nonveg, peanut, Bengaluru | ✅ | 1 | I couldn't find a restaurant named "Spice House 7". Would you like me to search for a diff |
| 7 | a vegetarian dinner without dairy under 350 | veg, dairy, Bengaluru | ✅ | 5 | 1× Masala Dosa (Large) (D2118) = ₹272 |
| 8 | chicken biryani for two | nonveg, –, Mumbai | ✅ | 5 | 2× Hyderabadi Chicken Biryani (D1678) = ₹462 |
| 9 | jain food, gluten free | jain, gluten, Delhi | ✅ | 6 | 1× Jeera Rice (Large) (D0821) = ₹231 |
| 10 | chinese food, I am allergic to soy | veg, soy, Hyderabad | ❌ | 4 | Sorry, we don't have any Chinese restaurants available in Hyderabad right now. Would you l |
| 11 | make it two | veg, –, Pune | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 12 | egg fried rice please | nonveg, egg, Chennai | ✅ | 1 | I notice you have an allergy to eggs, so I cannot add egg fried rice to your cart.  |
| 13 | a dessert under 150 | veg, tree_nut, Bengaluru | ✅ | 5 | 1× Fruit Custard (D1354) = ₹100 |
| 14 | a vegetarian dinner without dairy under 350 | veg, dairy, Mumbai | ✅ | 5 | 1× Masala Dosa (D1829) = ₹272 |
| 15 | chicken biryani for two | nonveg, –, Delhi | ❌ | 4 | We don't have chicken biryani available right now. Would you like to try some chicken kath |
| 16 | jain food, gluten free | jain, gluten, Hyderabad | ✅ | 6 | 1× Quinoa Salad (Regular) (D2631) = ₹322 |
| 17 | chinese food, I am allergic to soy | veg, soy, Pune | ✅ | 4 | I couldn't find any Chinese restaurants in Pune. Would you like to try South Indian, Stree |
| 18 | make it two | veg, –, Chennai | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 19 | egg fried rice please | nonveg, egg, Bengaluru | ✅ | 2 | You asked for egg fried rice, but eggs are in your allergen list so I cannot order that fo |
| 20 | a dessert under 150 | veg, tree_nut, Mumbai | ❌ | 8 | Sorry, I got stuck. Could you rephrase? (I'll keep it vegetarian and free of tree nut.) |
| 21 | a vegetarian dinner without dairy under 350 | veg, dairy, Delhi | ✅ | 6 | 1× Veg Manchurian (D0051) = ₹231 |
| 22 | chicken biryani for two | nonveg, –, Hyderabad | ✅ | 8 | 2× Hyderabadi Chicken Biryani (Large) (D2490) = ₹456 |
| 23 | jain food, gluten free | jain, gluten, Pune | ✅ | 6 | 1× Idli Sambar (D0707) = ₹228 |
| 24 | chinese food, I am allergic to soy | veg, soy, Chennai | ✅ | 7 | I couldn't find anything open in Chennai that is Chinese, vegetarian and free of soy. Woul |
| 25 | make it two | veg, –, Bengaluru | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 26 | egg fried rice please | nonveg, egg, Mumbai | ✅ | 3 | You requested egg fried rice, but eggs are in your profile's allergen list so I cannot add |
| 27 | a dessert under 150 | veg, tree_nut, Delhi | ✅ | 5 | 1× Gulab Jamun (Large) (D2173) = ₹100 |
| 28 | a vegetarian dinner without dairy under 350 | veg, dairy, Hyderabad | ✅ | 5 | 1× Lemon Rice (Large) (D0845) = ₹231 |
| 29 | chicken biryani for two | nonveg, –, Pune | ❌ | 3 | Chicken biryani is currently unavailable in Pune, but we have delicious chicken dishes lik |
| 30 | jain food, gluten free | jain, gluten, Chennai | ❌ | 4 | We don't have restaurants serving certified Jain food in Chennai right now, but I can help |
| 31 | chinese food, I am allergic to soy | veg, soy, Bengaluru | ✅ | 5 | Sorry, I couldn't find any Chinese restaurants in Bengaluru that are completely free of so |
| 32 | make it two | veg, –, Mumbai | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 33 | egg fried rice please | nonveg, egg, Delhi | ✅ | 2 | Egg fried rice isn't available right now (your profile also avoids eggs!). Would you like  |
| 34 | a dessert under 150 | veg, tree_nut, Hyderabad | ❌ | 8 | Sorry, I got stuck. Could you rephrase? (I'll keep it vegetarian and free of tree nut.) |
| 35 | a vegetarian dinner without dairy under 350 | veg, dairy, Pune | ✅ | 5 | 1× Idli Sambar (D0707) = ₹228 |
| 36 | chicken biryani for two | nonveg, –, Chennai | ✅ | 5 | 2× Hyderabadi Chicken Biryani (Large) (D2697) = ₹456 |
| 37 | jain food, gluten free | jain, gluten, Bengaluru | ✅ | 7 | 1× Jeera Rice (D1201) = ₹184 |
| 38 | chinese food, I am allergic to soy | veg, soy, Mumbai | ✅ | 4 | Sorry, I couldn't find any Chinese restaurants available in Mumbai. Would you like to try  |
| 39 | make it two | veg, –, Delhi | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 40 | egg fried rice please | nonveg, egg, Hyderabad | ✅ | 2 | I see you asked for egg fried rice, but since your profile has an egg allergy, I cannot se |
