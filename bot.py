import os
import asyncio
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

API_URL = os.getenv("API_URL", "http://localhost:3000")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN")
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
ADMIN_ROLE_ID = os.getenv("ADMIN_ROLE_ID")

if not DISCORD_TOKEN or not ADMIN_TOKEN:
    print("DISCORD_TOKEN and ADMIN_TOKEN required")
    exit(1)

async def api_post(path, data):
    async with aiohttp.ClientSession() as session:
        async with session.post(f"{API_URL}{path}", json=data) as resp:
            return await resp.json()

def dur_str(d):
    m = {"1d": "1 Day", "7d": "7 Days", "30d": "30 Days", "lifetime": "Lifetime"}
    return m.get(d, d)

def is_admin(interaction: discord.Interaction):
    if interaction.user.guild_permissions.administrator:
        return True
    if ADMIN_ROLE_ID:
        role = discord.utils.get(interaction.guild.roles, id=int(ADMIN_ROLE_ID))
        return role in interaction.user.roles if role else False
    return False

intents = discord.Intents.default()
client = commands.Bot(command_prefix=None, intents=intents)
tree = client.tree

@client.event
async def on_ready():
    print(f"[Bot] Logged in as {client.user}")
    try:
        guild_id = os.getenv("GUILD_ID")
        if guild_id:
            await tree.sync(guild=discord.Object(id=int(guild_id)))
            print(f"[Bot] Slash commands synced to guild {guild_id}")
        else:
            await tree.sync()
            print("[Bot] Slash commands synced globally")
    except Exception as e:
        print(f"[Bot] Slash sync note: {e}")

async def genkey_response(ctx, duration):
    data = await api_post("/api/generate", {"admin_token": ADMIN_TOKEN, "duration": duration})
    if data.get("success"):
        expires = data["expires_at"]
        exp_str = "Lifetime" if expires == "lifetime" else expires
        await ctx.send(f"✅ **Key Created**\n`{data['key']}`\nDuration: {dur_str(duration)}\nExpires: {exp_str}")
    else:
        await ctx.send(f"❌ {data.get('message', 'Unknown error')}")

async def revoke_response(ctx, key):
    data = await api_post("/api/revoke", {"admin_token": ADMIN_TOKEN, "key": key.upper()})
    await ctx.send(f"✅ **Key Revoked**: `{key.upper()}`" if data.get("success") else f"❌ {data.get('message', 'Unknown error')}")

async def unrevoke_response(ctx, key):
    data = await api_post("/api/unrevoke", {"admin_token": ADMIN_TOKEN, "key": key.upper()})
    await ctx.send(f"✅ **Key Unrevoked**: `{key.upper()}`" if data.get("success") else f"❌ {data.get('message', 'Unknown error')}")

async def keys_response(ctx):
    data = await api_post("/api/keys", {"admin_token": ADMIN_TOKEN})
    if not data.get("success") or not data.get("keys"):
        return await ctx.send("📭 No keys found.")
    keys = data["keys"][:25]
    msg = f"**Keys ({len(data['keys'])} total, showing {len(keys)})**\n"
    for k in keys:
        icon = "🔴" if k["revoked"] else ("✅" if k["used"] else "⚪")
        status = "Revoked" if k["revoked"] else (f"Used ({k['hwid'][:8]}...)" if k["hwid"] else "Available")
        msg += f"{icon} `{k['key']}` {status} - {dur_str(k['duration'])}\n"
    if len(data["keys"]) > 25:
        msg += f"\n*...and {len(data['keys']) - 25} more*"
    await ctx.send(msg)

async def check_response(ctx, key):
    data = await api_post("/api/check", {"admin_token": ADMIN_TOKEN, "key": key.upper()})
    if not data.get("success"):
        return await ctx.send(f"❌ {data.get('message', 'Unknown error')}")
    k = data["key"]
    status = "🔴 **REVOKED**" if k["revoked"] else ("✅ Used" if k["used"] else "⚪ Available")
    msg = f"**Key Status**\n`{k['key']}`\nStatus: {status}\n"
    msg += f"Duration: {dur_str(k['duration'])}\nCreated: {k['created_at']}\n"
    msg += f"Expiry: {'Lifetime' if k['expires_at'] == 'lifetime' else k['expires_at']}\n"
    if k["hwid"]: msg += f"HWID: `{k['hwid']}`\n"
    if k["last_verified"]: msg += f"Last Verify: {k['last_verified']}\n"
    await ctx.send(msg)

# --- SLASH COMMANDS ---

@tree.command(name="genkeycustom", description="Create key with custom days")
@app_commands.describe(days="Number of days (1-3650)")
async def genkeycustom_slash(interaction: discord.Interaction, days: int):
    if not is_admin(interaction):
        return await interaction.response.send_message("❌ No permission.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    await genkey_response(interaction.followup, f"{days}d")

@tree.command(name="unrevoke", description="Unrevoke a key")
@app_commands.describe(key="Key to unrevoke")
async def unrevoke_slash(interaction: discord.Interaction, key: str):
    if not is_admin(interaction):
        return await interaction.response.send_message("❌ No permission.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    await unrevoke_response(interaction.followup, key)

@tree.command(name="genkey", description="Create a new license key")
@app_commands.describe(duration="Key duration")
@app_commands.choices(duration=[
    app_commands.Choice(name="1 Day", value="1d"),
    app_commands.Choice(name="7 Days", value="7d"),
    app_commands.Choice(name="30 Days", value="30d"),
    app_commands.Choice(name="Lifetime", value="lifetime"),
])
async def genkey_slash(interaction: discord.Interaction, duration: str):
    if not is_admin(interaction):
        return await interaction.response.send_message("❌ No permission.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    await genkey_response(interaction.followup, duration)

@tree.command(name="revoke", description="Revoke a key")
@app_commands.describe(key="Key to revoke")
async def revoke_slash(interaction: discord.Interaction, key: str):
    if not is_admin(interaction):
        return await interaction.response.send_message("❌ No permission.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    await revoke_response(interaction.followup, key)

@tree.command(name="keys", description="List all keys")
async def keys_slash(interaction: discord.Interaction):
    if not is_admin(interaction):
        return await interaction.response.send_message("❌ No permission.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    await keys_response(interaction.followup)

@tree.command(name="check", description="Check key status")
@app_commands.describe(key="Key to check")
async def check_slash(interaction: discord.Interaction, key: str):
    if not is_admin(interaction):
        return await interaction.response.send_message("❌ No permission.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    await check_response(interaction.followup, key)

if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
