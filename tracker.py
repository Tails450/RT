import json
import os
import requests

UNIVERSE_ID = "8935072632"
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
STATE_FILE = "state.json"


def load_state():
  if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
      return json.load(f)
  return {
      "badges": {},
      "gamepasses": {},
      "subplaces": {},
      "last_updated": "",
      "initialized": False,
  }


def save_state(state):
  with open(STATE_FILE, "w") as f:
    json.dump(state, f, indent=2)


def send_alert(title, name, description, color=5814783):
  payload = {
      "embeds": [{"title": title, "description": f"**{name}**\n{description}", "color": color}]
  }
  requests.post(WEBHOOK_URL, json=payload)


def main():
  state = load_state()
  first_run = not state["initialized"]

  # ----------------------------------------------------
  # 1. Check Main Game Update Timestamp
  # ----------------------------------------------------
  game_url = f"https://games.roblox.com/v1/games?universeIds={UNIVERSE_ID}"
  try:
    game_res = requests.get(game_url).json()
    if "data" in game_res and len(game_res["data"]) > 0:
      game_data = game_res["data"][0]
      current_updated = game_data.get("updated", "")
      
      if not first_run and state.get("last_updated") and state["last_updated"] != current_updated:
        send_alert(
            "🚀 Game Updated!",
            game_data.get("name", "Roblox Game"),
            f"The developer just pushed a studio update to the experience!",
            color=16711680 # Red highlight for game updates
        )
      state["last_updated"] = current_updated
  except Exception as e:
    print(f"Error checking game updates: {e}")

  # ----------------------------------------------------
  # 2. Check Subplaces (Universe Places)
  # ----------------------------------------------------
  places_url = f"https://develop.roblox.com/v2/universes/{UNIVERSE_ID}/places?limit=50&sortOrder=Asc"
  try:
    places_res = requests.get(places_url).json()
    if "data" in places_res:
      for place in places_res["data"]:
        pid = str(place["id"])
        p_name = place.get("name", "Unknown Place")
        
        if pid not in state["subplaces"]:
          state["subplaces"][pid] = p_name
          if not first_run:
            send_alert("🗺️ New Subplace Created!", p_name, f"Place ID: {pid}")
        else:
          # Check if subplace name changed
          if state["subplaces"][pid] != p_name:
            if not first_run:
              send_alert("✏️ Subplace Renamed!", f"Old: {state['subplaces'][pid]} ➔ New: {p_name}", f"Place ID: {pid}")
            state["subplaces"][pid] = p_name
  except Exception as e:
    print(f"Error checking subplaces: {e}")

  # ----------------------------------------------------
  # 3. Check Badges & Badge Updates (Name/Description changes)
  # ----------------------------------------------------
  badge_url = f"https://badges.roblox.com/v1/universe/{UNIVERSE_ID}/badges?limit=50&sortOrder=Desc"
  try:
    badge_res = requests.get(badge_url).json()
    if "data" in badge_res:
      for badge in badge_res["data"]:
        bid = str(badge["id"])
        b_name = badge["name"]
        b_desc = badge.get("description", "No description")
        
        if bid not in state["badges"]:
          state["badges"][bid] = {"name": b_name, "description": b_desc}
          if not first_run:
            send_alert("🚨 New Badge Added!", b_name, b_desc)
        else:
          # Check if existing badge was updated
          old_badge = state["badges"][bid]
          if old_badge["name"] != b_name or old_badge["description"] != b_desc:
            if not first_run:
              send_alert(
                  "🔄 Badge Updated!",
                  f"**{b_name}** (ID: {bid})",
                  f"**Old Desc:** {old_badge['description']}\n**New Desc:** {b_desc}"
              )
            state["badges"][bid] = {"name": b_name, "description": b_desc}
  except Exception as e:
    print(f"Error checking badges: {e}")

  # ----------------------------------------------------
  # 4. Check Gamepasses
  # ----------------------------------------------------
  gp_url = f"https://games.roblox.com/v1/games/{UNIVERSE_ID}/game-passes?limit=50"
  try:
    gp_res = requests.get(gp_url).json()
    if "data" in gp_res:
      for gp in gp_res["data"]:
        gid = str(gp["id"])
        g_name = gp["name"]
        price = gp.get("price")
        
        if gid not in state["gamepasses"]:
          state["gamepasses"][gid] = g_name
          if not first_run:
            price_text = f"Price: {price} Robux" if price is not None else "Off-sale"
            send_alert("🛒 New Gamepass Added!", g_name, price_text)
  except Exception as e:
    print(f"Error checking gamepasses: {e}")

  state["initialized"] = True
  save_state(state)


if __name__ == "__main__":
  main()
