# ==============================
# Run bot
# ==============================
import discord
from discord.ext import commands
from discord import app_commands
import json
import os
from datetime import datetime
import random
import asyncio

# ==============================
# File paths
# ==============================
CONFIG_FILE = "currency_config.json"
BALANCES_FILE = "balances.json"
DAILY_FILE = "daily_rewards.json"
COMMAND_LOG_FILE = "command_logs.txt"
ANNOUNCE_FILE = "announce_channels.json"
BANK_FILE = "bank_accounts.json"

# ==============================
# Helpers for JSON storage
# ==============================
def load_json(filename):
    if os.path.exists(filename):
        with open(filename, "r") as f:
            return json.load(f)
    return {}

def save_json(filename, data):
    with open(filename, "w") as f:
        json.dump(data, f, indent=4)

currency_config = load_json(CONFIG_FILE)
balances = load_json(BALANCES_FILE)
daily_rewards = load_json(DAILY_FILE)
announce_channels = load_json(ANNOUNCE_FILE)
bank_accounts = load_json(BANK_FILE)

def save_bank():
    save_json(BANK_FILE, bank_accounts)

def get_currency_name(guild_id: str):
    return currency_config.get(guild_id, {}).get("currency_name", "Coins")

# ==============================
# Logging slash commands
# ==============================
def log_command(interaction: discord.Interaction):
    guild = interaction.guild
    user = interaction.user
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    guild_name = guild.name if guild else "DM"
    guild_invite = f"https://discord.com/channels/{guild.id}" if guild else "N/A"

    log_entry = (
        f"[{timestamp}] {user} (ID: {user.id}) ran command '{interaction.command.name}' "
        f"in guild '{guild_name}' (ID: {guild.id if guild else 'N/A'}) | Invite: {guild_invite}\n"
    )

    with open(COMMAND_LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_entry)

# ==============================
# Slash Command Group: cg
# ==============================
class CurrencyGroup(app_commands.Group):
    loot_cooldowns = {}  # {guild_id: {user_id: timestamp}}

    def __init__(self):
        super().__init__(name="cg", description="Currency game commands")

    # ------------------------------
    # Currency setup
    # ------------------------------
    @app_commands.command(name="currencyset", description="Set this server's custom currency name (Admin only)")
    @app_commands.checks.has_permissions(administrator=True)
    async def currencyset(self, interaction: discord.Interaction, name: str):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        currency_config[guild_id] = {"currency_name": name}
        save_json(CONFIG_FILE, currency_config)
        await interaction.response.send_message(
            f"✅ Currency for **{interaction.guild.name}** set to **{name}**."
        )

    @app_commands.command(name="currencyname", description="Check this server's currency name")
    async def currencyname(self, interaction: discord.Interaction):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        await interaction.response.send_message(
            f"💰 This server’s currency is: **{get_currency_name(guild_id)}**."
        )

    @app_commands.command(name="give", description="Give currency to a user (Admin only)")
    @app_commands.checks.has_permissions(administrator=True)
    async def give(self, interaction: discord.Interaction, user: discord.Member, amount: int):
        log_command(interaction)
        guild_id = str(interaction.guild.id)

        if amount <= 0:
            await interaction.response.send_message("⚠️ Amount must be positive!", ephemeral=True)
            return
        if amount > 10_000_000:
            await interaction.response.send_message("⚠️ Max amount you can give is **10,000,000**.", ephemeral=True)
            return

        if guild_id not in balances:
            balances[guild_id] = {}

        user_id = str(user.id)
        balances[guild_id][user_id] = balances[guild_id].get(user_id, 0) + amount
        save_json(BALANCES_FILE, balances)

        currency_name = get_currency_name(guild_id)
        if user.id == interaction.user.id:
            await interaction.response.send_message(
                f"✅ You gave yourself **{amount:,} {currency_name}**."
            )
        else:
            await interaction.response.send_message(
                f"✅ Gave **{amount:,} {currency_name}** to {user.mention}."
            )

    @app_commands.command(name="balance", description="Check your balance or someone else's balance")
    async def balance(self, interaction: discord.Interaction, user: discord.Member = None):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        currency_name = get_currency_name(guild_id)

        if user is None:
            user = interaction.user

        user_id = str(user.id)
        amount = balances.get(guild_id, {}).get(user_id, 0)

        if user.id == interaction.user.id:
            await interaction.response.send_message(
                f"💰 You have **{amount:,} {currency_name}**."
            )
        else:
            await interaction.response.send_message(
                f"💰 {user.mention} has **{amount:,} {currency_name}**."
            )

    @app_commands.command(name="baltop", description="Show the top 15 users with the most balance")
    async def baltop(self, interaction: discord.Interaction):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        currency_name = get_currency_name(guild_id)

        if guild_id not in balances or not balances[guild_id]:
            await interaction.response.send_message("⚠️ No balances found in this server yet.")
            return

        top_balances = sorted(
            balances[guild_id].items(), key=lambda x: x[1], reverse=True
        )

        leaderboard = []
        for i, (user_id, amount) in enumerate(top_balances[:15], start=1):
            member = interaction.guild.get_member(int(user_id))
            name = member.mention if member else f"Unknown User ({user_id})"
            leaderboard.append(f"**{i}.** {name} — {amount:,} {currency_name}")

        embed = discord.Embed(
            title=f"🏆 Top 15 Richest ({currency_name})",
            description="\n".join(leaderboard),
            color=discord.Color.gold()
        )
        await interaction.response.send_message(embed=embed)

    # ------------------------------
    # Daily & Announce
    # ------------------------------
    @app_commands.command(name="setdaily", description="Set a daily reward amount for a user (Admin only)")
    @app_commands.checks.has_permissions(administrator=True)
    async def setdaily(self, interaction: discord.Interaction, user: discord.Member, amount: int):
        log_command(interaction)
        guild_id = str(interaction.guild.id)

        if amount < 0:
            await interaction.response.send_message("⚠️ Daily amount must be zero or positive!", ephemeral=True)
            return
        if amount > 1_000_000:
            await interaction.response.send_message("⚠️ Max daily reward is **1,000,000**.", ephemeral=True)
            return

        if guild_id not in daily_rewards:
            daily_rewards[guild_id] = {}

        daily_rewards[guild_id][str(user.id)] = amount
        save_json(DAILY_FILE, daily_rewards)

        currency_name = get_currency_name(guild_id)
        await interaction.response.send_message(
            f"✅ Set a daily reward of **{amount:,} {currency_name}** for {user.mention}."
        )

    @app_commands.command(name="setannouncechannel", description="Set the channel for announcements (Admin only)")
    @app_commands.checks.has_permissions(administrator=True)
    async def setannouncechannel(self, interaction: discord.Interaction, channel: discord.TextChannel):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        announce_channels[guild_id] = channel.id
        save_json(ANNOUNCE_FILE, announce_channels)
        await interaction.response.send_message(f"✅ Announcement channel set to {channel.mention}")

    # ------------------------------
    # Loot Command (wallet only)
    # ------------------------------
    @app_commands.command(name="loot", description="Loot a random % of another user's wallet (7 day cooldown)")
    async def loot(self, interaction: discord.Interaction, user: discord.Member):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        looter_id = str(interaction.user.id)
        target_id = str(user.id)

        if user.id == interaction.user.id:
            await interaction.response.send_message("⚠️ You cannot loot yourself!", ephemeral=True)
            return

        now = datetime.utcnow().timestamp()
        last_used = self.loot_cooldowns.get(guild_id, {}).get(looter_id, 0)
        if now - last_used < 604800:  # 7 days
            remaining = int(604800 - (now - last_used))
            days = remaining // 86400
            hours = (remaining % 86400) // 3600
            minutes = (remaining % 3600) // 60
            await interaction.response.send_message(
                f"⏳ You can loot again in {days}d {hours}h {minutes}m.",
                ephemeral=True
            )
            return

        if guild_id not in balances or target_id not in balances[guild_id]:
            await interaction.response.send_message("⚠️ That user has no money to loot.", ephemeral=True)
            return

        target_balance = balances[guild_id][target_id]
        if target_balance <= 0:
            await interaction.response.send_message("⚠️ That user has nothing to loot.", ephemeral=True)
            return

        zero_chance = min(70, target_balance // 100000)
        if random.randint(1, 100) <= zero_chance:
            looted_amount = 0
        else:
            percent = random.randint(5, 30)
            looted_amount = target_balance * percent // 100

        balances[guild_id][target_id] -= looted_amount
        balances[guild_id][looter_id] = balances[guild_id].get(looter_id, 0) + looted_amount
        save_json(BALANCES_FILE, balances)

        if guild_id not in self.loot_cooldowns:
            self.loot_cooldowns[guild_id] = {}
        self.loot_cooldowns[guild_id][looter_id] = now

        currency_name = get_currency_name(guild_id)
        if looted_amount == 0:
            await interaction.response.send_message(
                f"😬 You tried to loot {user.mention}, but you got **0 {currency_name}**!"
            )
        else:
            await interaction.response.send_message(
                f"🪓 You looted **{looted_amount:,} {currency_name}** from {user.mention}'s **wallet**!"
            )

    # ------------------------------
    # Bank System
    # ------------------------------
    bank = app_commands.Group(name="bank", description="Bank account commands")

    @bank.command(name="deposit", description="Deposit money into your bank account")
    async def deposit(self, interaction: discord.Interaction, amount: int):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        user_id = str(interaction.user.id)
        currency_name = get_currency_name(guild_id)

        if amount <= 0:
            await interaction.response.send_message("⚠️ Deposit amount must be positive!", ephemeral=True)
            return

        wallet = balances.get(guild_id, {}).get(user_id, 0)
        if wallet < amount:
            await interaction.response.send_message("⚠️ You don’t have enough money in your wallet!", ephemeral=True)
            return

        if guild_id not in bank_accounts:
            bank_accounts[guild_id] = {}
        if user_id not in bank_accounts[guild_id]:
            bank_accounts[guild_id][user_id] = {"balance": 0, "upgrade_total": 0}

        balances[guild_id][user_id] -= amount
        bank_accounts[guild_id][user_id]["balance"] += amount
        save_json(BALANCES_FILE, balances)
        save_bank()

        await interaction.response.send_message(
            f"🏦 You deposited **{amount:,} {currency_name}** into your bank!"
        )

    @bank.command(name="withdraw", description="Withdraw money from your bank account")
    async def withdraw(self, interaction: discord.Interaction, amount: int):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        user_id = str(interaction.user.id)
        currency_name = get_currency_name(guild_id)

        if amount <= 0:
            await interaction.response.send_message("⚠️ Withdraw amount must be positive!", ephemeral=True)
            return

        bank_data = bank_accounts.get(guild_id, {}).get(user_id, {"balance": 0, "upgrade_total": 0})
        if bank_data["balance"] < amount:
            await interaction.response.send_message("⚠️ You don’t have that much in your bank!", ephemeral=True)
            return

        bank_data["balance"] -= amount
        balances[guild_id][user_id] = balances[guild_id].get(user_id, 0) + amount
        save_bank()
        save_json(BALANCES_FILE, balances)

        await interaction.response.send_message(
            f"💸 You withdrew **{amount:,} {currency_name}** from your bank!"
        )

    @bank.command(name="upgrade", description="Upgrade your bank security (max 399 total)")
    async def upgrade(self, interaction: discord.Interaction, amount: int):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        user_id = str(interaction.user.id)
        currency_name = get_currency_name(guild_id)

        if amount <= 0:
            await interaction.response.send_message("⚠️ Upgrade amount must be positive!", ephemeral=True)
            return

        if guild_id not in bank_accounts:
            bank_accounts[guild_id] = {}
        if user_id not in bank_accounts[guild_id]:
            bank_accounts[guild_id][user_id] = {"balance": 0, "upgrade_total": 0}

        bank_data = bank_accounts[guild_id][user_id]
        wallet = balances.get(guild_id, {}).get(user_id, 0)

        if wallet < amount:
            await interaction.response.send_message("⚠️ You don’t have enough money in your wallet!", ephemeral=True)
            return

        if bank_data["upgrade_total"] >= 399:
            await interaction.response.send_message("🏆 Your bank is already max protected (loot-proof)!")
            return

        upgrade_amount = min(amount, 399 - bank_data["upgrade_total"])
        balances[guild_id][user_id] -= upgrade_amount
        bank_data["upgrade_total"] += upgrade_amount

        save_json(BALANCES_FILE, balances)
        save_bank()

        msg = f"✅ You invested **{upgrade_amount} {currency_name}** into your bank security. (Total = {bank_data['upgrade_total']}/399)"
        if bank_data["upgrade_total"] >= 399:
            msg += "\n🏆 Your bank is now **MAX LEVEL & Loot-Proof Forever**!"
        await interaction.response.send_message(msg)

    @bank.command(name="loot", description="Loot another player's bank balance (blocked if max protected)")
    async def bank_loot(self, interaction: discord.Interaction, target: discord.Member):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        attacker_id = str(interaction.user.id)
        target_id = str(target.id)
        currency_name = get_currency_name(guild_id)

        if attacker_id == target_id:
            await interaction.response.send_message("⚠️ You can’t loot yourself!", ephemeral=True)
            return

        target_bank = bank_accounts.get(guild_id, {}).get(target_id, {"balance": 0, "upgrade_total": 0})
        if target_bank["upgrade_total"] >= 399:
            await interaction.response.send_message(f"🔒 {target.display_name}'s bank is **max protected** and cannot be looted!")
            return

        if target_bank["balance"] <= 0:
            await interaction.response.send_message(f"⚠️ {target.display_name} has no {currency_name} in their bank to loot!")
            return

        loot_amount = target_bank["balance"] // 2
        target_bank["balance"] -= loot_amount

        if guild_id not in balances:
            balances[guild_id] = {}
        balances[guild_id][attacker_id] = balances[guild_id].get(attacker_id, 0) + loot_amount

        save_bank()
        save_json(BALANCES_FILE, balances)

        await interaction.response.send_message(
            f"🏦 You looted **{loot_amount:,} {currency_name}** from {target.display_name}'s **bank**!"
        )

    # ------------------------------
    # Bet System
    # ------------------------------
    @app_commands.command(name="bet", description="Bet coins on head/tail with another user or alone")
    async def bet(self, interaction: discord.Interaction, choice: str, user: discord.Member = None, amount: int = 0):
        log_command(interaction)
        guild_id = str(interaction.guild.id)
        bettor_id = str(interaction.user.id)
        currency_name = get_currency_name(guild_id)

        choice = choice.lower()
        if choice not in ["head", "tail"]:
            await interaction.response.send_message("⚠️ You must choose **head** or **tail**!", ephemeral=True)
            return

        if amount <= 0:
            await interaction.response.send_message("⚠️ You must specify a positive bet amount!", ephemeral=True)
            return

        wallet_bettor = balances.get(guild_id, {}).get(bettor_id, 0)
        if wallet_bettor < amount:
            await interaction.response.send_message("⚠️ You don’t have enough coins for this bet!", ephemeral=True)
            return

        if user is None or user.id == interaction.user.id:
            # Solo bet
            balances[guild_id][bettor_id] -= amount
            result = random.choice(["head", "tail"])
            if flip == choice:
                balances[guild_id][bettor_id] += amount * 2
                await interaction.response.send_message(f"🪙 Coin flip: **{flip.upper()}**! You won **{amount} {currency_name}**!")
            else:
                await interaction.response.send_message(f"🪙 Coin flip: **{flip.upper()}**! You lost **{amount} {currency_name}**!")
            save_json(BALANCES_FILE, balances)
        else:
            # Duel bet
            opponent_id = str(user.id)
            wallet_opponent = balances.get(guild_id, {}).get(opponent_id, 0)
            if wallet_opponent < amount:
                await interaction.response.send_message(f"⚠️ {user.display_name} does not have enough coins to accept this bet.", ephemeral=True)
                return

            # Ask opponent to accept
            msg = await interaction.response.send_message(
                f"{user.mention}, {interaction.user.display_name} has challenged you to a **{choice.upper()} bet** of **{amount} {currency_name}**. React ✅ to accept.",
                ephemeral=False
            )

            def check(reaction, reactor):
                return reactor.id == user.id and str(reaction.emoji) == "✅"

            try:
                # Wait for reaction
                message = await interaction.original_response()
                await message.add_reaction("✅")
                reaction, reactor = await bot.wait_for("reaction_add", timeout=30.0, check=check)
            except asyncio.TimeoutError:
                await message.edit(content=f"⚠️ {user.display_name} did not accept the bet in time.")
                return

            # Both users lose amount first
            balances[guild_id][bettor_id] -= amount
            balances[guild_id][opponent_id] -= amount

            flip = random.choice(["head", "tail"])
            if flip == choice:
                winner_id = bettor_id
            else:
                winner_id = opponent_id

            balances[guild_id][winner_id] += amount * 2
            save_json(BALANCES_FILE, balances)
            winner = interaction.guild.get_member(int(winner_id))
            await message.edit(content=f"🪙 Coin flip: **{flip.upper()}**! {winner.mention} won **{amount * 2} {currency_name}**!")

# ==============================
# Bot setup
# ==============================
intents = discord.Intents.default()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")
    try:
        bot.tree.add_command(CurrencyGroup())
        await bot.tree.sync()
        print("✅ Slash commands synced.")
    except Exception as e:
        print(f"❌ Failed to sync commands: {e}")

# ==============================
# Log ALL messages
# ==============================
@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    guild = message.guild
    channel = message.channel

    guild_name = guild.name if guild else "DM"
    guild_id = guild.id if guild else "DM"
    channel_name = channel.name if isinstance(channel, discord.TextChannel) else "DM"
    channel_id = channel.id if isinstance(channel, discord.TextChannel) else "DM"

    log_entry = (
        f"[{timestamp}] {message.author} (ID: {message.author.id}) "
        f"in guild '{guild_name}' (ID: {guild_id}) "
        f"channel '{channel_name}' (ID: {channel_id}):\n"
        f"    {message.content}\n"
    )

    with open(COMMAND_LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_entry)

    await bot.process_commands(message)

# ==============================
# Run bot
# ==============================
bot.run(os.environ["BOT_TOKEN"])
