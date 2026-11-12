import json
import os
import sys
import requests

UNIVERSE_ID = "8935072632"
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
STATE_FILE = "state.json"


def load_state():
  if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
      data = json.load(f)
      if "enabled" not in data:
        data["enabled"] = True
      return data
  return {
      "enabled": True,
      "total_badges": 0,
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
      "embeds": [{
          "title": title,
          "description": f"**{name}**\n{description}",
          "color": color,
      }]
  }
  res = requests.post(WEBHOOK_URL, json=payload)
  if res.status_code >= 400:
    print(f"Discord Webhook Error ({res.status_code}): {res.text}")
  else:
    print(f"Sent Discord alert: {title} - {name}")


def fetch_all_cursor_pages(base_url):
  all_items = []
  cursor = ""
  while True:
    url = f"{base_url}&cursor={cursor}" if cursor else base_url
    res = requests.get(url).json()
    all_items.extend(res.get("data", []))
    cursor = res.get("nextPageCursor")
    if not cursor:
      break
  return all_items


def fetch_all_gamepasses(universe_id):
  all_passes = []
  page_token = ""
  base_url = f"https://apis.roblox.com/game-passes/v1/universes/{universe_id}/game-passes?passView=Full&pageSize=100"
  while True:
    url = f"{base_url}&pageToken={page_token}" if page_token else base_url
    res = requests.get(url).json()
    all_passes.extend(res.get("gamePasses", []))
    page_token = res.get("nextPageToken")
    if not page_token:
      break
  return all_passes


def main():
  state = load_state()

  # Handle Toggle Commands
  if "--disable" in sys.argv:
    if state.get("enabled", True):
      state["enabled"] = False
      save_state(state)
      send_alert(
          "🔴 Notifier Turned OFF",
          "Void's IQ Obby Notifier",
          "Scheduled checks are now paused. Run the workflow with 'Enable' to"
          " resume.",
          color=15158332,  # Red
      )
    return

  if "--enable" in sys.argv:
    if not state.get("enabled", True):
      state["enabled"] = True
      save_state(state)
      send_alert(
          "🟢 Notifier Turned ON",
          "Void's IQ Obby Notifier",
          "Scheduled checks are now active!",
          color=3066993,  # Green
      )

  # Stop immediately if the notifier is turned off
  if not state.get("enabled", True):
    print("Notifier is currently turned OFF. Skipping check.")
    return

  if "--test-discord" in sys.argv:
    send_alert(
        "✅ Webhook Connection Verified!",
        "Void's IQ Obby Notifier",
        "Your Discord webhook is working and ready to receive game alerts.",
        color=3066993,
    )
    return

  first_run = not state["initialized"]

  # 1. Check Main Game Update Timestamp
  game_url = f"https://games.roblox.com/v1/games?universeIds={UNIVERSE_ID}"
  try:
    game_res = requests.get(game_url).json()
    if "data" in game_res and len(game_res["data"]) > 0:
      game_data = game_res["data"][0]
      current_updated = game_data.get("updated", "")

      if (
          not first_run
          and state.get("last_updated")
          and state["last_updated"] != current_updated
      ):
        send_alert(
            "🚀 Game Updated!",
            game_data.get("name", "Roblox Game"),
            "The developer just pushed a studio update to the experience!",
            color=16711680,
        )
      state["last_updated"] = current_updated
  except Exception as e:
    print(f"Error checking game updates: {e}")

  # 2. Check All Subplaces (Oldest to Newest)
  places_url = f"https://develop.roblox.com/v2/universes/{UNIVERSE_ID}/places?limit=100&sortOrder=Asc"
  try:
    all_places = fetch_all_cursor_pages(places_url)
    all_places.sort(key=lambda x: int(x["id"]))
    ordered_subplaces = {}
    for place in all_places:
      pid = str(place["id"])
      p_name = place.get("name", "Unknown Place")

      if pid not in state["subplaces"]:
        if not first_run:
          send_alert("🗺️ New Subplace Created!", p_name, f"Place ID: {pid}")
      elif state["subplaces"][pid] != p_name:
        if not first_run:
          send_alert(
              "✏️ Subplace Renamed!",
              f"Old: {state['subplaces'][pid]} ➔ New: {p_name}",
              f"Place ID: {pid}",
          )
      ordered_subplaces[pid] = p_name
    if ordered_subplaces:
      state["subplaces"] = ordered_subplaces
  except Exception as e:
    print(f"Error checking subplaces: {e}")

  # 3. Check All Badges, Awarded Counts, and Total Count (Oldest to Newest)
  badge_url = f"https://badges.roblox.com/v1/universes/{UNIVERSE_ID}/badges?limit=100&sortOrder=Asc"
  try:
    all_badges = fetch_all_cursor_pages(badge_url)
    all_badges.sort(key=lambda x: int(x["id"]))
    ordered_badges = {}
    for badge in all_badges:
      bid = str(badge["id"])
      b_name = badge["name"]
      b_desc = badge.get("description") or "No description"
      awarded_count = badge.get("statistics", {}).get("awardedCount", 0)

      if bid not in state["badges"]:
        if not first_run:
          send_alert(
              "🚨 New Badge Added!",
              b_name,
              f"{b_desc}\nAll-time Awarded: {awarded_count:,}",
          )
      else:
        old_badge = state["badges"][bid]
        if (
            old_badge["name"] != b_name
            or old_badge["description"] != b_desc
            or old_badge.get("awarded_count") != awarded_count
        ):
          if not first_run:
            send_alert(
                "🔄 Badge Updated!",
                f"**{b_name}** (ID: {bid})",
                (
                    f"**Old Desc:** {old_badge['description']}\n**New Desc:**"
                    f" {b_desc}\n**Awarded Count:** {awarded_count:,}"
                ),
            )
      ordered_badges[bid] = {
          "name": b_name,
          "description": b_desc,
          "awarded_count": awarded_count,
      }
    if ordered_badges:
      state["badges"] = ordered_badges
    state["total_badges"] = len(all_badges)
  except Exception as e:
    print(f"Error checking badges: {e}")

  # 4. Check All Gamepasses (Oldest to Newest + Off-sale Status)
  try:
    all_passes = fetch_all_gamepasses(UNIVERSE_ID)
    all_passes.sort(key=lambda x: int(x["id"]))
    ordered_gamepasses = {}
    for gp in all_passes:
      gid = str(gp["id"])
      g_name = gp["name"]
      price = gp.get("price")
      is_for_sale = gp.get("isForSale", price is not None)

      status_text = (
          f"{price} Robux" if (is_for_sale and price is not None) else "Off-sale"
      )

      if gid not in state["gamepasses"]:
        if not first_run:
          send_alert(
              "🛒 New Gamepass Added!",
              g_name,
              f"Status: {status_text}",
          )
      else:
        old_gp = state["gamepasses"][gid]
        if isinstance(old_gp, dict):
          if old_gp.get("name") != g_name or old_gp.get("status") != status_text:
            if not first_run:
              send_alert(
                  "🏷️ Gamepass Updated!",
                  f"**{g_name}** (ID: {gid})",
                  (
                      f"**Old:** {old_gp.get('name')} ({old_gp.get('status')})\n"
                      f"**New:** {g_name} ({status_text})"
                  ),
              )

      ordered_gamepasses[gid] = {
          "name": g_name,
          "status": status_text,
      }
    if ordered_gamepasses:
      state["gamepasses"] = ordered_gamepasses
  except Exception as e:
    print(f"Error checking gamepasses: {e}")

  state["initialized"] = True
  save_state(state)


if __name__ == "__main__":
  main()
