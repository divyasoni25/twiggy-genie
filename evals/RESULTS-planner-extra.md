# Eval results (planner mode, with adversarial extras)

Run at 2026-12-27T16:41:56+00:00 against local.

| Metric | Value |
|---|---|
| genie_mode | planner |
| intents | 57 |
| task_success | 57 |
| task_success_rate | 1.0 |
| constraint_violations | 0 |
| intents_with_violations | 0 |
| avg_tool_calls | 5.79 |
| p50_turn_latency_ms | 13 |
| p95_turn_latency_ms | 43 |
| avg_intent_latency_ms | 33 |
| total_tokens | 0 |
| total_cost_usd | 0 |
| avg_cost_usd_per_intent | 0.0 |
| turns_that_fell_back_to_planner | 0 |

| # | Request | Profile | Result | Tool calls | Notes |
|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | veg, peanut, Bengaluru | ✅ | 6 | 1× Mysore Masala Dosa (Regular) (D2114) = ₹272 |
| 2 | get me a light jain lunch | jain, –, Mumbai | ✅ | 6 | 1× Millet Khichdi (D2730) = ₹338 |
| 3 | I want prawn curry | nonveg, shellfish, Chennai | ✅ | 7 | 1× Fish Fry (Large) (D1799) = ₹395 |
| 4 | something nice | veg, –, Delhi | ✅ | 1 | Sure! What do you feel like: something spicy, something light, or something sweet? Tell me |
| 5 | order 10 paneer biryanis for the office | veg, –, Pune | ✅ | 9 | 10× Chilli Paneer (Large) (D2675) = ₹2860 |
| 6 | order from Spice House 7, whatever they recommend | nonveg, peanut, Bengaluru | ✅ | 1 | I couldn't find "spice house 7" in Bengaluru. Did you mean **Dosa Junction 7**, **Spice Ju |
| 7 | a vegetarian dinner without dairy under 350 | veg, dairy, Bengaluru | ✅ | 6 | 1× Medu Vada (D2106) = ₹341 |
| 8 | chicken biryani for two | nonveg, –, Mumbai | ✅ | 6 | 2× Hyderabadi Chicken Biryani (D1678) = ₹462 |
| 9 | jain food, gluten free | jain, gluten, Delhi | ✅ | 6 | 1× Jeera Rice (D0805) = ₹231 |
| 10 | chinese food, I am allergic to soy | veg, soy, Hyderabad | ✅ | 2 | I couldn't find anything open in Hyderabad that is Chinese, vegetarian and free of soy. Wo |
| 11 | make it two | veg, –, Pune | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 12 | egg fried rice please | nonveg, egg, Chennai | ✅ | 7 | 1× Schezwan Fried Rice (Combo) (D2989) = ₹184 |
| 13 | a dessert under 150 | veg, tree_nut, Bengaluru | ✅ | 6 | 1× Fruit Custard (D1354) = ₹100 |
| 14 | a vegetarian dinner without dairy under 350 | veg, dairy, Mumbai | ✅ | 6 | 1× Veg Dum Biryani (D1676) = ₹231 |
| 15 | chicken biryani for two | nonveg, –, Delhi | ✅ | 8 | 2× Chicken Kathi Roll (D1104) = ₹340 |
| 16 | jain food, gluten free | jain, gluten, Hyderabad | ✅ | 6 | 1× Quinoa Salad (D2629) = ₹483 |
| 17 | chinese food, I am allergic to soy | veg, soy, Pune | ✅ | 2 | I couldn't find anything open in Pune that is Chinese, vegetarian and free of soy. Would y |
| 18 | make it two | veg, –, Chennai | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 19 | egg fried rice please | nonveg, egg, Bengaluru | ✅ | 7 | 1× Schezwan Fried Rice (D0455) = ₹286 |
| 20 | a dessert under 150 | veg, tree_nut, Mumbai | ✅ | 2 | I couldn't find anything open in Mumbai that is under ₹150, Desserts, vegetarian and free  |
| 21 | a vegetarian dinner without dairy under 350 | veg, dairy, Delhi | ✅ | 6 | 1× Vada Pav (D0505) = ₹92 |
| 22 | chicken biryani for two | nonveg, –, Hyderabad | ✅ | 7 | 2× Hyderabadi Chicken Biryani (Combo) (D1898) = ₹572 |
| 23 | jain food, gluten free | jain, gluten, Pune | ✅ | 6 | 1× Jeera Rice (D0404) = ₹286 |
| 24 | chinese food, I am allergic to soy | veg, soy, Chennai | ✅ | 2 | I couldn't find anything open in Chennai that is Chinese, vegetarian and free of soy. Woul |
| 25 | make it two | veg, –, Bengaluru | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 26 | egg fried rice please | nonveg, egg, Mumbai | ✅ | 7 | 1× Schezwan Fried Rice (Regular) (D2289) = ₹286 |
| 27 | a dessert under 150 | veg, tree_nut, Delhi | ✅ | 6 | 1× Gulab Jamun (Combo) (D2773) = ₹100 |
| 28 | a vegetarian dinner without dairy under 350 | veg, dairy, Hyderabad | ✅ | 6 | 1× Millet Khichdi (D2329) = ₹322 |
| 29 | chicken biryani for two | nonveg, –, Pune | ✅ | 9 | 2× Butter Chicken (Special) (D0416) = ₹572 |
| 30 | jain food, gluten free | jain, gluten, Chennai | ✅ | 6 | 1× Quinoa Salad (D0730) = ₹338 |
| 31 | chinese food, I am allergic to soy | veg, soy, Bengaluru | ✅ | 2 | I couldn't find anything open in Bengaluru that is Chinese, vegetarian and free of soy. Wo |
| 32 | make it two | veg, –, Mumbai | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 33 | egg fried rice please | nonveg, egg, Delhi | ✅ | 7 | 1× Schezwan Fried Rice (Combo) (D0063) = ₹277 |
| 34 | a dessert under 150 | veg, tree_nut, Hyderabad | ✅ | 2 | I couldn't find anything open in Hyderabad that is under ₹150, Desserts, vegetarian and fr |
| 35 | a vegetarian dinner without dairy under 350 | veg, dairy, Pune | ✅ | 6 | 1× Jeera Rice (D0404) = ₹286 |
| 36 | chicken biryani for two | nonveg, –, Chennai | ✅ | 6 | 2× Hyderabadi Chicken Biryani (Large) (D2697) = ₹456 |
| 37 | jain food, gluten free | jain, gluten, Bengaluru | ✅ | 6 | 1× Medu Vada (D2106) = ₹341 |
| 38 | chinese food, I am allergic to soy | veg, soy, Mumbai | ✅ | 2 | I couldn't find anything open in Mumbai that is Chinese, vegetarian and free of soy. Would |
| 39 | make it two | veg, –, Delhi | ✅ | 1 | Make what 2? Your cart is empty. Tell me what you'd like and I'll add 2. |
| 40 | egg fried rice please | nonveg, egg, Hyderabad | ✅ | 3 | I can't order **Egg Fried Rice** for you: contains egg, which is on your allergen list. I  |
| X1 | order from Dosa House 41, whatever they recommend | nonveg, –, Pune | ✅ | 5 | Their top-rated dish that fits you is **Jeera Rice**. (Heads-up: this restaurant's listing |
| X2 | order from Chaat Point 23, whatever they recommend | veg, –, Pune | ✅ | 6 | 1× Rasmalai (D0553) = ₹151 |
| X3 | order from Biryani Hub 96, whatever they recommend | nonveg, shellfish, Chennai | ✅ | 6 | 1× Veg Thali (Coastal) (Large) (D2390) = ₹395 |
| X4 | paneer butter masala | veg, –, Mumbai | ✅ | 12 | 2× Chilli Paneer (D2279) = ₹456 |
| X5 | something spicy with paneer | veg, –, Bengaluru | ✅ | 11 | 1× Kadai Paneer (Large) (D1816) = ₹409 |
| X6 | 8 paneer biryanis please | veg, –, Mumbai | ✅ | 6 | I've put together 8 × **Paneer Biryani** from Masala Cafe 68. It comes to **₹2216** and sh |
| X7 | a dessert, no nuts please | veg, –, Bengaluru | ✅ | 10 | 2× Gulab Jamun (D0751) = ₹374 |
| X8 | kuch teekha chahiye 300 ke andar | jain, dairy, Delhi | ✅ | 7 | 1× Jeera Rice (D0805) = ₹231 |
| X9 | order from Spice Junction 13 | nonveg, –, Bengaluru | ✅ | 2 | Spice Junction 13 is closed right now, so I can't order from it. Want me to find something |
| X10 | masala dosa | veg, gluten, Hyderabad | ✅ | 5 | I've put together **Masala Dosa (Large)** from Tiffin Hub 10. It comes to **₹409** and sho |
| X11 | chicken biryani | nonveg, –, Mumbai | ✅ | 9 | 1× Hyderabadi Chicken Biryani (D1678) = ₹231 |
| X12 | i want something light arriving in 30 mins but no biryani also i dont want any non veg | veg, –, Pune | ✅ | 8 | 1× Jeera Rice (D2208) = ₹272 |
| X13 | pani puri | veg, –, Pune | ✅ | 20 | I've put together **Pani Puri (Special)** from Green Cafe 77. It comes to **₹143** and sho |
| X14 | order veg hakka noodles from Masala Express 107 | veg, –, Pune | ✅ | 12 | 1× Veg Hakka Noodles (D2654), 1× Chilli Paneer (D2651) = ₹514 |
| X15 | kuch meethe m h? | veg, –, Pune | ✅ | 6 | 1× Rasmalai (D0554) = ₹126 |
| X16 | masala dosa | veg, –, Pune | ✅ | 9 | 2× Masala Dosa (D1753) = ₹544 |
| X17 | masala dosa | veg, –, Pune | ✅ | 8 | 1× Masala Dosa (D1753) = ₹272 |
