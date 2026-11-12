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


def send_alert(title, name, description, color=5814783, image_url=None):
  embed = {
      "title": title,
      "description": f"**{name}**\n{description}",
      "color": color,
  }
  if image_url:
    embed["thumbnail"] = {"url": image_url}

  payload = {"embeds": [embed]}
  res = requests.post(WEBHOOK_URL, json=payload)
  if res.status_code >= 400:
    print(f"Discord Webhook Error ({res.status_code}): {res.text}")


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


def fetch_badge_thumbnails(badge_ids):
  """Fetches valid CDN image URLs for a list of badge IDs."""
  thumbnails = {}
  # Roblox Thumbnails API accepts up to 100 IDs per request
  for i in range(0, len(badge_ids), 100):
    chunk = ",".join(str(bid) for bid in badge_ids[i : i + 100])
    url = f"https://thumbnails.roblox.com/v1/badges/icons?badgeIds={chunk}&size=150x150&format=Png&isCircular=false"
    try:
      res = requests.get(url).json()
      for item in res.get("data", []):
        if item.get("state") == "Completed" and item.get("imageUrl"):
          thumbnails[str(item["targetId"])] = item["imageUrl"]
    except Exception as e:
      print(f"Error fetching badge thumbnails: {e}")
  return thumbnails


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


def send_badge_catalog():
  """Fetches live badge data + icons and sends the full catalog to Discord."""
  badge_url = f"https://badges.roblox.com/v1/universes/{UNIVERSE_ID}/badges?limit=100&sortOrder=Asc"
  all_badges = fetch_all_cursor_pages(badge_url)
  all_badges.sort(key=lambda x: int(x["id"]))

  if not all_badges:
    send_alert(
        "⚠️ Badge Catalog", "No badges found for this game.", "", color=15158332
    )
    return

  badge_ids = [b["id"] for b in all_badges]
  thumbnails = fetch_badge_thumbnails(badge_ids)

  send_alert(
      "🛡️ Void's IQ Obby - Badge Catalog",
      f"Total Badges in Game: **{len(all_badges)}**",
      "Here is the complete list of badges ordered from oldest to newest:",
      color=3066993,
  )

  embeds_batch = []
  for badge in all_badges:
    bid = str(badge["id"])
    b_name = badge["name"]
    b_desc = badge.get("description") or "No description"
    awarded_count = badge.get("statistics", {}).get("awardedCount", 0)
    thumb_url = thumbnails.get(bid)

    embed = {
        "title": b_name,
        "description": (
            f"{b_desc}\n\n"
            f"🏆 **Awarded All-Time:** `{awarded_count:,}`\n"
            f"🆔 *Badge ID: {bid}*"
        ),
        "color": 5814783,
    }
    if thumb_url:
      embed["thumbnail"] = {"url": thumb_url}

    embeds_batch.append(embed)

    if len(embeds_batch) == 10:
      requests.post(WEBHOOK_URL, json={"embeds": embeds_batch})
      embeds_batch = []

  if embeds_batch:
    requests.post(WEBHOOK_URL, json={"embeds": embeds_batch})


def main():
  state = load_state()

  if "--disable" in sys.argv:
    if state.get("enabled", True):
      state["enabled"] = False
      save_state(state)
      send_alert(
          "🔴 Notifier Turned OFF",
          "Void's IQ Obby Notifier",
          "Scheduled checks are now paused.",
          color=15158332,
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
          color=3066993,
      )

  if "--send-catalog" in sys.argv:
    send_badge_catalog()
    return

  if not state.get("enabled", True):
    return

  if "--test-discord" in sys.argv:
    send_alert(
        "✅ Webhook Connection Verified!",
        "Void's IQ Obby Notifier",
        "Your Discord webhook is working.",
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
            "The developer just pushed a studio update!",
            color=16711680,
        )
      state["last_updated"] = current_updated
  except Exception as e:
    print(f"Error checking game updates: {e}")

  # 2. Check Subplaces (Oldest to Newest)
  places_url = f"https://develop.roblox.com/v2/universes/{UNIVERSE_ID}/places?limit=100&sortOrder=Asc"
  try:
    all_places = fetch_all_cursor_pages(places_url)
    all_places.sort(key=lambda x: int(x["id"]))
    ordered_subplaces = {}
    for place in all_places:
      pid = str(place["id"])
      p_name = place.get("name", "Unknown Place")
      if pid not in state["subplaces"] and not first_run:
        send_alert("🗺️ New Subplace Created!", p_name, f"Place ID: {pid}")
      ordered_subplaces[pid] = p_name
    if ordered_subplaces:
      state["subplaces"] = ordered_subplaces
  except Exception as e:
    print(f"Error checking subplaces: {e}")

  # 3. Check Badges (Oldest to Newest + Live CDN Icons)
  badge_url = f"https://badges.roblox.com/v1/universes/{UNIVERSE_ID}/badges?limit=100&sortOrder=Asc"
  try:
    all_badges = fetch_all_cursor_pages(badge_url)
    all_badges.sort(key=lambda x: int(x["id"]))
    badge_ids = [b["id"] for b in all_badges]
    thumbnails = fetch_badge_thumbnails(badge_ids)

    ordered_badges = {}
    for badge in all_badges:
      bid = str(badge["id"])
      b_name = badge["name"]
      b_desc = badge.get("description") or "No description"
      awarded_count = badge.get("statistics", {}).get("awardedCount", 0)
      thumb_url = thumbnails.get(bid)

      if bid not in state["badges"] and not first_run:
        send_alert(
            "🚨 New Badge Added!",
            b_name,
            f"{b_desc}\nAwarded All-Time: {awarded_count:,}",
            image_url=thumb_url,
        )
      elif bid in state["badges"]:
        old_badge = state["badges"][bid]
        if (
            old_badge.get("name") != b_name
            or old_badge.get("description") != b_desc
        ):
          if not first_run:
            send_alert(
                "🔄 Badge Updated!",
                f"**{b_name}** (ID: {bid})",
                (
                    f"**Old Desc:** {old_badge.get('description')}\n"
                    f"**New Desc:** {b_desc}\n"
                    f"**Awarded Count:** {awarded_count:,}"
                ),
                image_url=thumb_url,
            )

      ordered_badges[bid] = {
          "name": b_name,
          "description": b_desc,
          "awarded_count": awarded_count,
          "icon_url": thumb_url,
      }
    if ordered_badges:
      state["badges"] = ordered_badges
    state["total_badges"] = len(all_badges)
  except Exception as e:
    print(f"Error checking badges: {e}")

  # 4. Check Gamepasses (Oldest to Newest + Off-sale Status)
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

      if gid not in state["gamepasses"] and not first_run:
        send_alert("🛒 New Gamepass Added!", g_name, f"Status: {status_text}")

      ordered_gamepasses[gid] = {"name": g_name, "status": status_text}
    if ordered_gamepasses:
      state["gamepasses"] = ordered_gamepasses
  except Exception as e:
    print(f"Error checking gamepasses: {e}")

  state["initialized"] = True
  save_state(state)


if __name__ == "__main__":
  main()
