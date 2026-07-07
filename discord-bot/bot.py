"""
Bot Discord de protection - Anti-raid, anti-spam, modération complète.
Auteur: généré avec Emergent.
"""
import os
import re
import json
import asyncio
import logging
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Chargement config
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

TOKEN = os.environ.get("DISCORD_TOKEN")
PREFIX = os.environ.get("PREFIX", "+")
MOD_LOG_CHANNEL_ID = int(os.environ.get("MOD_LOG_CHANNEL_ID", "0") or 0)
MUTE_ROLE_NAME = os.environ.get("MUTE_ROLE_NAME", "Muted")

with open(BASE_DIR / "config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

WARNS_FILE = BASE_DIR / "warns.json"
if not WARNS_FILE.exists():
    WARNS_FILE.write_text("{}", encoding="utf-8")


def load_warns():
    with open(WARNS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_warns(data):
    with open(WARNS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("protect-bot")

# ---------------------------------------------------------------------------
# Intents & Bot
# ---------------------------------------------------------------------------
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True
intents.messages = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# ---------------------------------------------------------------------------
# Stockage runtime (en mémoire)
# ---------------------------------------------------------------------------
# user_id -> deque[timestamps] pour anti-spam
spam_tracker: dict[int, deque] = defaultdict(lambda: deque(maxlen=20))
# guild_id -> deque[timestamps] pour anti-raid (joins)
join_tracker: dict[int, deque] = defaultdict(lambda: deque(maxlen=50))
# guild_id -> bool en mode lockdown
lockdown_state: dict[int, bool] = {}

INVITE_REGEX = re.compile(
    r"(discord\.(gg|com/invite|io|me|li)|discordapp\.com/invite)/\w+",
    re.IGNORECASE,
)
URL_REGEX = re.compile(r"https?://[^\s]+", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def is_immune(member: discord.Member) -> bool:
    """Un membre est immunisé si owner, admin ou rôle protégé."""
    if member.guild.owner_id == member.id:
        return True
    if member.guild_permissions.administrator:
        return True
    immune_roles = {r.lower() for r in CONFIG.get("immune_role_names", [])}
    for role in member.roles:
        if role.name.lower() in immune_roles:
            return True
    return False


async def get_or_create_mute_role(guild: discord.Guild) -> discord.Role | None:
    """Récupère ou crée le rôle Muted et l'applique sur tous les salons."""
    role = discord.utils.get(guild.roles, name=MUTE_ROLE_NAME)
    if role is None:
        try:
            role = await guild.create_role(
                name=MUTE_ROLE_NAME,
                reason="Rôle de mute créé par le bot de protection",
                colour=discord.Colour.dark_grey(),
            )
        except discord.Forbidden:
            return None
    # Assurer les permissions sur tous les salons
    for channel in guild.channels:
        try:
            overwrite = channel.overwrites_for(role)
            if (
                overwrite.send_messages is not False
                or overwrite.add_reactions is not False
                or overwrite.speak is not False
            ):
                overwrite.send_messages = False
                overwrite.add_reactions = False
                overwrite.speak = False
                await channel.set_permissions(
                    role, overwrite=overwrite, reason="Config rôle Muted"
                )
        except (discord.Forbidden, discord.HTTPException):
            continue
    return role


async def send_mod_log(guild: discord.Guild, embed: discord.Embed):
    """Envoie un log dans le salon de modération."""
    channel = None
    if MOD_LOG_CHANNEL_ID:
        channel = guild.get_channel(MOD_LOG_CHANNEL_ID)
    if channel is None:
        channel = discord.utils.get(guild.text_channels, name="mod-logs")
    if channel is None:
        channel = discord.utils.get(guild.text_channels, name="logs")
    if channel is not None:
        try:
            await channel.send(embed=embed)
        except discord.Forbidden:
            log.warning("Impossible d'envoyer un log dans %s", channel)


def build_log_embed(
    title: str,
    description: str,
    color: discord.Colour,
    fields: list[tuple[str, str, bool]] | None = None,
) -> discord.Embed:
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.now(timezone.utc),
    )
    if fields:
        for name, value, inline in fields:
            embed.add_field(name=name, value=value, inline=inline)
    embed.set_footer(text="Bot de protection")
    return embed


# ---------------------------------------------------------------------------
# Système de warns + auto-modération escalade
# ---------------------------------------------------------------------------
async def add_warn(member: discord.Member, reason: str, moderator: str = "AutoMod"):
    warns = load_warns()
    gid = str(member.guild.id)
    uid = str(member.id)
    warns.setdefault(gid, {}).setdefault(uid, [])
    warns[gid][uid].append(
        {
            "reason": reason,
            "moderator": moderator,
            "date": datetime.now(timezone.utc).isoformat(),
        }
    )
    count = len(warns[gid][uid])
    save_warns(warns)

    embed = build_log_embed(
        "Avertissement",
        f"{member.mention} a reçu un warn ({count} au total)",
        discord.Colour.yellow(),
        fields=[("Raison", reason, False), ("Modérateur", moderator, True)],
    )
    await send_mod_log(member.guild, embed)

    # Escalade auto
    automod = CONFIG["automod"]
    if count >= automod["warn_threshold_ban"]:
        await punish_ban(member, f"Auto-ban: {count} warns atteints")
    elif count >= automod["warn_threshold_kick"]:
        await punish_kick(member, f"Auto-kick: {count} warns atteints")
    elif count >= automod["warn_threshold_mute"]:
        await punish_mute(member, 600, f"Auto-mute: {count} warns atteints")
    return count


async def punish_mute(member: discord.Member, seconds: int, reason: str):
    if is_immune(member):
        return
    role = await get_or_create_mute_role(member.guild)
    if role is None:
        return
    try:
        await member.add_roles(role, reason=reason)
        embed = build_log_embed(
            "Mute",
            f"{member.mention} a été mute pendant {seconds}s",
            discord.Colour.orange(),
            fields=[("Raison", reason, False)],
        )
        await send_mod_log(member.guild, embed)
        await asyncio.sleep(seconds)
        if role in member.roles:
            await member.remove_roles(role, reason="Fin du mute")
    except discord.Forbidden:
        log.warning("Impossible de mute %s", member)


async def punish_kick(member: discord.Member, reason: str):
    if is_immune(member):
        return
    try:
        await member.kick(reason=reason)
        embed = build_log_embed(
            "Kick",
            f"{member} a été kick",
            discord.Colour.red(),
            fields=[("Raison", reason, False)],
        )
        await send_mod_log(member.guild, embed)
    except discord.Forbidden:
        log.warning("Impossible de kick %s", member)


async def punish_ban(member: discord.Member, reason: str):
    if is_immune(member):
        return
    try:
        await member.ban(reason=reason, delete_message_days=1)
        embed = build_log_embed(
            "Ban",
            f"{member} a été banni",
            discord.Colour.dark_red(),
            fields=[("Raison", reason, False)],
        )
        await send_mod_log(member.guild, embed)
    except discord.Forbidden:
        log.warning("Impossible de ban %s", member)


# ---------------------------------------------------------------------------
# Statut d'activité rotatif
# ---------------------------------------------------------------------------
STATUSES = [
    (discord.ActivityType.watching, "veiller sur le serveur"),
    (discord.ActivityType.playing, "protéger vos salons"),
    (discord.ActivityType.watching, "les raids venir"),
    (discord.ActivityType.listening, "les alertes anti-spam"),
    (discord.ActivityType.watching, "chaque message suspect"),
    (discord.ActivityType.playing, "au bouclier du serveur"),
    (discord.ActivityType.watching, "les intrus au loin"),
    (discord.ActivityType.competing, "la guerre contre les bots"),
    (discord.ActivityType.watching, "H24 - jamais je dors"),
    (discord.ActivityType.playing, "+help pour les commandes"),
    (discord.ActivityType.watching, "vos arrières"),
    (discord.ActivityType.listening, "au silence des trolls"),
]

_status_index = 0


@tasks.loop(seconds=45)
async def rotate_status():
    global _status_index
    activity_type, name = STATUSES[_status_index % len(STATUSES)]
    _status_index += 1
    try:
        await bot.change_presence(
            status=discord.Status.online,
            activity=discord.Activity(type=activity_type, name=name),
        )
    except Exception as e:  # noqa: BLE001
        log.warning("Impossible de changer le statut: %s", e)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------
@bot.event
async def on_ready():
    log.info("Bot connecté en tant que %s (id=%s)", bot.user, bot.user.id)
    if not rotate_status.is_running():
        rotate_status.start()


@bot.event
async def on_member_join(member: discord.Member):
    """Anti-raid : détection vagues de joins + kick comptes trop récents."""
    cfg = CONFIG["antiraid"]
    if not cfg["enabled"]:
        return

    # Kick comptes très jeunes
    min_days = cfg.get("kick_new_accounts_days", 0)
    if min_days > 0:
        age = datetime.now(timezone.utc) - member.created_at
        if age < timedelta(days=min_days):
            try:
                await member.kick(reason=f"Compte < {min_days} jours (anti-raid)")
                embed = build_log_embed(
                    "Anti-raid - compte jeune",
                    f"{member} kick (compte créé il y a {age.days}j)",
                    discord.Colour.red(),
                )
                await send_mod_log(member.guild, embed)
                return
            except discord.Forbidden:
                pass

    # Détection vagues de joins
    now = datetime.now(timezone.utc).timestamp()
    tracker = join_tracker[member.guild.id]
    tracker.append(now)
    recent = [t for t in tracker if now - t <= cfg["interval_seconds"]]
    if len(recent) >= cfg["max_joins"]:
        if not lockdown_state.get(member.guild.id):
            lockdown_state[member.guild.id] = True
            embed = build_log_embed(
                "ALERTE ANTI-RAID",
                f"{len(recent)} joins en {cfg['interval_seconds']}s détectés - lockdown activé",
                discord.Colour.dark_red(),
            )
            await send_mod_log(member.guild, embed)
            await do_lockdown(member.guild, cfg["lockdown_duration_seconds"])


async def do_lockdown(guild: discord.Guild, duration: int):
    """Verrouille l'envoi de messages pour @everyone dans tous les salons texte."""
    changed = []
    for channel in guild.text_channels:
        try:
            overwrite = channel.overwrites_for(guild.default_role)
            previous = overwrite.send_messages
            overwrite.send_messages = False
            await channel.set_permissions(
                guild.default_role, overwrite=overwrite, reason="Lockdown anti-raid"
            )
            changed.append((channel, previous))
        except (discord.Forbidden, discord.HTTPException):
            continue
    await asyncio.sleep(duration)
    for channel, previous in changed:
        try:
            overwrite = channel.overwrites_for(guild.default_role)
            overwrite.send_messages = previous
            await channel.set_permissions(
                guild.default_role, overwrite=overwrite, reason="Fin du lockdown"
            )
        except (discord.Forbidden, discord.HTTPException):
            continue
    lockdown_state[guild.id] = False
    embed = build_log_embed(
        "Fin du lockdown", "Les salons sont ré-ouverts", discord.Colour.green()
    )
    await send_mod_log(guild, embed)


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or message.guild is None:
        return
    if is_immune(message.author):
        await bot.process_commands(message)
        return

    content = message.content
    lower = content.lower()

    # --- Anti mentions massives ---
    cfg_m = CONFIG["antimentions"]
    if cfg_m["enabled"]:
        if cfg_m["block_everyone_here"] and (
            "@everyone" in content or "@here" in content
        ):
            try:
                await message.delete()
            except discord.HTTPException:
                pass
            await add_warn(message.author, "Mention @everyone/@here interdite")
            return
        total_mentions = (
            len(message.mentions) + len(message.role_mentions)
        )
        if total_mentions >= cfg_m["max_mentions"]:
            try:
                await message.delete()
            except discord.HTTPException:
                pass
            await add_warn(
                message.author, f"Mentions massives ({total_mentions})"
            )
            return

    # --- Anti-liens ---
    cfg_l = CONFIG["antilinks"]
    if cfg_l["enabled"]:
        if cfg_l["block_invites"] and INVITE_REGEX.search(content):
            try:
                await message.delete()
            except discord.HTTPException:
                pass
            await add_warn(message.author, "Invitation Discord interdite")
            return
        if cfg_l["block_all_links"]:
            urls = URL_REGEX.findall(content)
            whitelist = [d.lower() for d in cfg_l.get("whitelist_domains", [])]
            for url in urls:
                if not any(w in url.lower() for w in whitelist):
                    try:
                        await message.delete()
                    except discord.HTTPException:
                        pass
                    await add_warn(message.author, f"Lien interdit: {url}")
                    return

    # --- Badwords ---
    cfg_b = CONFIG["badwords"]
    if cfg_b["enabled"]:
        for word in cfg_b["words"]:
            if word and word.lower() in lower:
                try:
                    await message.delete()
                except discord.HTTPException:
                    pass
                await add_warn(message.author, f"Mot interdit: {word}")
                return

    # --- Anti-spam ---
    cfg_s = CONFIG["antispam"]
    if cfg_s["enabled"]:
        now = datetime.now(timezone.utc).timestamp()
        buf = spam_tracker[message.author.id]
        buf.append(now)
        recent = [t for t in buf if now - t <= cfg_s["interval_seconds"]]
        if len(recent) >= cfg_s["max_messages"]:
            buf.clear()
            # supprimer les derniers messages
            try:
                async for m in message.channel.history(
                    limit=cfg_s["max_messages"] + 3
                ):
                    if m.author.id == message.author.id and (
                        datetime.now(timezone.utc) - m.created_at
                    ).total_seconds() <= cfg_s["interval_seconds"] + 2:
                        try:
                            await m.delete()
                        except discord.HTTPException:
                            pass
            except discord.HTTPException:
                pass
            if cfg_s["punishment"] == "mute":
                asyncio.create_task(
                    punish_mute(
                        message.author,
                        cfg_s["mute_duration_seconds"],
                        "Spam détecté",
                    )
                )
            elif cfg_s["punishment"] == "kick":
                await punish_kick(message.author, "Spam détecté")
            elif cfg_s["punishment"] == "ban":
                await punish_ban(message.author, "Spam détecté")
            return

    await bot.process_commands(message)


# ---------------------------------------------------------------------------
# Commandes manuelles de modération
# ---------------------------------------------------------------------------
def has_mod():
    async def predicate(ctx: commands.Context):
        return (
            ctx.author.guild_permissions.kick_members
            or ctx.author.guild_permissions.ban_members
            or ctx.author.guild_permissions.manage_messages
            or ctx.author.guild_permissions.administrator
        )

    return commands.check(predicate)


@bot.command(name="help")
async def help_cmd(ctx: commands.Context):
    embed = discord.Embed(
        title="Commandes du bot de protection",
        color=discord.Colour.blurple(),
        description=f"Préfixe : `{PREFIX}`",
    )
    embed.add_field(
        name="Modération",
        value=(
            f"`{PREFIX}ban @user [raison]` - Bannir\n"
            f"`{PREFIX}kick @user [raison]` - Expulser\n"
            f"`{PREFIX}mute @user [durée_sec] [raison]` - Rendre muet\n"
            f"`{PREFIX}unmute @user` - Retirer le mute\n"
            f"`{PREFIX}warn @user [raison]` - Avertir\n"
            f"`{PREFIX}warns @user` - Voir les warns\n"
            f"`{PREFIX}unwarn @user` - Retirer tous les warns\n"
            f"`{PREFIX}clear [nombre]` - Supprimer N messages"
        ),
        inline=False,
    )
    embed.add_field(
        name="Serveur",
        value=(
            f"`{PREFIX}lockdown [durée_sec]` - Verrouiller\n"
            f"`{PREFIX}unlock` - Déverrouiller\n"
            f"`{PREFIX}slowmode [sec]` - Mode lent\n"
            f"`{PREFIX}status` - État de protection\n"
            f"`{PREFIX}setlog #salon` - Salon des logs"
        ),
        inline=False,
    )
    await ctx.send(embed=embed)


@bot.command(name="ban")
@has_mod()
async def cmd_ban(ctx, member: discord.Member, *, reason: str = "Aucune raison"):
    if is_immune(member):
        return await ctx.send("Impossible : ce membre est immunisé.")
    await member.ban(reason=reason, delete_message_days=1)
    await ctx.send(f"{member} banni. Raison: {reason}")
    embed = build_log_embed(
        "Ban manuel",
        f"{member} banni par {ctx.author}",
        discord.Colour.dark_red(),
        fields=[("Raison", reason, False)],
    )
    await send_mod_log(ctx.guild, embed)


@bot.command(name="kick")
@has_mod()
async def cmd_kick(ctx, member: discord.Member, *, reason: str = "Aucune raison"):
    if is_immune(member):
        return await ctx.send("Impossible : ce membre est immunisé.")
    await member.kick(reason=reason)
    await ctx.send(f"{member} expulsé. Raison: {reason}")
    embed = build_log_embed(
        "Kick manuel",
        f"{member} kick par {ctx.author}",
        discord.Colour.red(),
        fields=[("Raison", reason, False)],
    )
    await send_mod_log(ctx.guild, embed)


@bot.command(name="mute")
@has_mod()
async def cmd_mute(
    ctx, member: discord.Member, duration: int = 600, *, reason: str = "Aucune raison"
):
    if is_immune(member):
        return await ctx.send("Impossible : ce membre est immunisé.")
    await ctx.send(f"{member} mute pour {duration}s.")
    await punish_mute(member, duration, f"Manuel par {ctx.author}: {reason}")


@bot.command(name="unmute")
@has_mod()
async def cmd_unmute(ctx, member: discord.Member):
    role = discord.utils.get(ctx.guild.roles, name=MUTE_ROLE_NAME)
    if role and role in member.roles:
        await member.remove_roles(role, reason=f"Unmute par {ctx.author}")
        await ctx.send(f"{member} n'est plus mute.")
    else:
        await ctx.send("Ce membre n'est pas mute.")


@bot.command(name="warn")
@has_mod()
async def cmd_warn(ctx, member: discord.Member, *, reason: str = "Aucune raison"):
    if is_immune(member):
        return await ctx.send("Impossible : ce membre est immunisé.")
    count = await add_warn(member, reason, moderator=str(ctx.author))
    await ctx.send(f"{member} averti ({count} warns au total).")


@bot.command(name="warns")
@has_mod()
async def cmd_warns(ctx, member: discord.Member):
    warns = load_warns()
    user_warns = warns.get(str(ctx.guild.id), {}).get(str(member.id), [])
    if not user_warns:
        return await ctx.send(f"{member} n'a aucun warn.")
    embed = discord.Embed(
        title=f"Warns de {member}", color=discord.Colour.yellow()
    )
    for i, w in enumerate(user_warns[-10:], 1):
        embed.add_field(
            name=f"#{i} - {w['moderator']}",
            value=f"{w['reason']}\n*{w['date'][:19]}*",
            inline=False,
        )
    embed.set_footer(text=f"Total: {len(user_warns)}")
    await ctx.send(embed=embed)


@bot.command(name="unwarn")
@has_mod()
async def cmd_unwarn(ctx, member: discord.Member):
    warns = load_warns()
    gid, uid = str(ctx.guild.id), str(member.id)
    if warns.get(gid, {}).get(uid):
        warns[gid][uid] = []
        save_warns(warns)
        await ctx.send(f"Warns de {member} réinitialisés.")
    else:
        await ctx.send("Ce membre n'a pas de warns.")


@bot.command(name="clear", aliases=["purge"])
@has_mod()
async def cmd_clear(ctx, amount: int = 10):
    amount = max(1, min(amount, 100))
    deleted = await ctx.channel.purge(limit=amount + 1)
    msg = await ctx.send(f"{len(deleted) - 1} messages supprimés.")
    await asyncio.sleep(3)
    try:
        await msg.delete()
    except discord.HTTPException:
        pass


@bot.command(name="lockdown")
@has_mod()
async def cmd_lockdown(ctx, duration: int = 300):
    await ctx.send(f"Lockdown pendant {duration}s...")
    await do_lockdown(ctx.guild, duration)


@bot.command(name="unlock")
@has_mod()
async def cmd_unlock(ctx):
    for channel in ctx.guild.text_channels:
        try:
            overwrite = channel.overwrites_for(ctx.guild.default_role)
            overwrite.send_messages = None
            await channel.set_permissions(
                ctx.guild.default_role, overwrite=overwrite, reason="Unlock manuel"
            )
        except discord.HTTPException:
            continue
    lockdown_state[ctx.guild.id] = False
    await ctx.send("Serveur déverrouillé.")


@bot.command(name="slowmode")
@has_mod()
async def cmd_slowmode(ctx, seconds: int = 0):
    seconds = max(0, min(seconds, 21600))
    await ctx.channel.edit(slowmode_delay=seconds)
    await ctx.send(f"Mode lent défini à {seconds}s.")


@bot.command(name="setlog")
@has_mod()
async def cmd_setlog(ctx, channel: discord.TextChannel):
    global MOD_LOG_CHANNEL_ID
    MOD_LOG_CHANNEL_ID = channel.id
    await ctx.send(
        f"Salon de logs défini sur {channel.mention}. "
        f"(Pour persistance, mets `MOD_LOG_CHANNEL_ID={channel.id}` dans le .env)"
    )


@bot.command(name="status")
async def cmd_status(ctx):
    c = CONFIG
    embed = discord.Embed(title="État de la protection", color=discord.Colour.green())
    embed.add_field(
        name="Anti-spam",
        value=f"{'ON' if c['antispam']['enabled'] else 'OFF'} — {c['antispam']['max_messages']} msg / {c['antispam']['interval_seconds']}s",
        inline=False,
    )
    embed.add_field(
        name="Anti-raid",
        value=f"{'ON' if c['antiraid']['enabled'] else 'OFF'} — {c['antiraid']['max_joins']} joins / {c['antiraid']['interval_seconds']}s",
        inline=False,
    )
    embed.add_field(
        name="Anti-liens",
        value=f"invites: {c['antilinks']['block_invites']}, tous liens: {c['antilinks']['block_all_links']}",
        inline=False,
    )
    embed.add_field(
        name="Anti-mentions",
        value=f"max: {c['antimentions']['max_mentions']}, @everyone: {c['antimentions']['block_everyone_here']}",
        inline=False,
    )
    embed.add_field(
        name="Badwords", value=f"{len(c['badwords']['words'])} mots filtrés", inline=False
    )
    embed.add_field(
        name="Escalade automod",
        value=f"mute@{c['automod']['warn_threshold_mute']} / kick@{c['automod']['warn_threshold_kick']} / ban@{c['automod']['warn_threshold_ban']}",
        inline=False,
    )
    await ctx.send(embed=embed)


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CheckFailure):
        await ctx.send("Tu n'as pas la permission pour cette commande.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"Argument manquant. Utilise `{PREFIX}help`.")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("Argument invalide (mention un membre correct).")
    elif isinstance(error, commands.CommandNotFound):
        return
    else:
        log.exception("Erreur commande", exc_info=error)
        await ctx.send("Une erreur est survenue.")


# ---------------------------------------------------------------------------
# Lancement
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if not TOKEN or TOKEN.startswith("colle-ici"):
        raise SystemExit(
            "ERREUR: Renseigne DISCORD_TOKEN dans le fichier .env "
            "(copie .env.example en .env)."
        )
    bot.run(TOKEN)
