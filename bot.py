"""TEEN TITANS RP/G: publicação de regras aprovadas e rolagens."""
import json
import logging
import os
import re
import secrets
from pathlib import Path

import discord
from discord import app_commands

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("titans")
ROOT = Path(__file__).resolve().parent
MENTIONS = discord.AllowedMentions.none()
MARKER = "TEEN-TITANS-RPG:"
GUILD_ID = int(os.getenv("DISCORD_GUILD_ID", "0") or "0")
ALLOWED_CHANNELS = {
    int(value.strip()) for value in os.getenv("DISCORD_CHANNEL_IDS", "").split(",")
    if value.strip()
}


SYSTEM_CATEGORY = "『 SISTEMAS 』"
# Explicitly approved publication channels, in the configured Discord server only.
SYSTEM_GUILD_ID = 1576941281744130119
SYSTEM_PUBLICATION_IDS = {1577137205086916783, 1577137205841887283,
                          1577137206533816373, 1577137207448178689, 1577140737064304784}
AFFECTION_CHANNEL = "⌘┊afeição"
RACE_CHANNEL = "⌘┊raças"
SHEET_CATEGORY = "『 FICHA 』"
SHEET_CHANNELS = ("modelo", "reservar-aparencia", "enviar-ficha", "enviar-skills", "enviar-criações")
EXISTING_APPEARANCE_ID = 1576993130907963412


async def ensure_system_structure(guild):
    """Add requested channels; preserve existing messages, roles and permissions."""
    if guild.id != SYSTEM_GUILD_ID:
        return {}
    channels = await guild.fetch_channels()
    categories = [c for c in channels if isinstance(c, discord.CategoryChannel)
                  and c.name == SYSTEM_CATEGORY]
    if len(categories) != 1:
        log.warning("ESTRUTURA: categoria SISTEMAS ausente ou ambígua.")
        return {}
    category = categories[0]
    reason = "Organização de raças e fichas solicitada pelo mestre"
    result = {}
    for key, name in (("afeicao", AFFECTION_CHANNEL), ("racas", RACE_CHANNEL)):
        matches = [c for c in channels if isinstance(c, discord.TextChannel)
                   and c.category_id == category.id and c.name == name]
        if len(matches) > 1:
            log.warning("ESTRUTURA: canal ambíguo: %s", name)
            continue
        try:
            channel = matches[0] if matches else await guild.create_text_channel(
                name, category=category, reason=reason)
            result[key] = channel
            log.info("ESTRUTURA: canal do sistema confirmado: %s (%s)", channel.name, channel.id)
        except discord.HTTPException as exc:
            log.warning("ESTRUTURA: falha em %s: HTTP %s", name, exc.status)

    try:
        sheets = [c for c in channels if isinstance(c, discord.CategoryChannel)
                  and c.name == SHEET_CATEGORY]
        if len(sheets) > 1:
            log.warning("ESTRUTURA: categoria FICHA ambígua.")
            return result
        sheet = sheets[0] if sheets else await guild.create_category(SHEET_CATEGORY, reason=reason)
        log.info("ESTRUTURA: categoria FICHA confirmada (%s)", sheet.id)
        for name in SHEET_CHANNELS:
            full = "⌘┊" + name
            matches = [c for c in channels if isinstance(c, discord.TextChannel)
                       and c.category_id == sheet.id and c.name == full]
            if len(matches) > 1:
                log.warning("ESTRUTURA: canal de ficha ambíguo: %s", full)
                continue
            try:
                if matches:
                    channel = matches[0]
                elif name == "reservar-aparencia":
                    old = next((c for c in channels if isinstance(c, discord.TextChannel)
                                and c.id == EXISTING_APPEARANCE_ID
                                and c.name in ("reserva-de-aparência", "reserva-de-aparencia")), None)
                    if old:
                        channel = await old.edit(name=full, category=sheet,
                                                 sync_permissions=False, reason=reason)
                        log.info("ESTRUTURA: reserva de aparência reaproveitada (%s)", channel.id)
                    else:
                        channel = await guild.create_text_channel(full, category=sheet, reason=reason)
                else:
                    channel = await guild.create_text_channel(full, category=sheet, reason=reason)
                log.info("ESTRUTURA: canal de ficha confirmado: %s (%s)", channel.name, channel.id)
            except discord.HTTPException as exc:
                log.warning("ESTRUTURA: falha em %s: HTTP %s", full, exc.status)
    except discord.HTTPException as exc:
        log.warning("ESTRUTURA: falha na categoria FICHA: HTTP %s", exc.status)
    return result


def roll(expression):
    match = re.fullmatch(r"(\d{0,2})d(\d{1,4})([+-]\d{1,4})?", expression.lower().replace(" ", ""))
    if not match:
        raise ValueError("Use NdM+X, por exemplo 2d20+3.")
    count, sides, modifier = int(match[1] or 1), int(match[2]), int(match[3] or 0)
    if not 1 <= count <= 50 or not 2 <= sides <= 1000:
        raise ValueError("Limite: 1 a 50 dados, 2 a 1000 faces.")
    values = [secrets.randbelow(sides) + 1 for _ in range(count)]
    return values, modifier, sum(values) + modifier


def load_publications():
    records = json.loads((ROOT / "publicacoes.json").read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("publicacoes.json deve conter uma lista.")
    seen = set()
    for item in records:
        key, channel, title, body = (item[k] for k in ("id", "channel_id", "title", "body"))
        if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9_-]{1,80}", key) or key in seen:
            raise ValueError("ID de publicação inválido ou repetido.")
        seen.add(key)
        if not isinstance(channel, str) or not channel.isdecimal():
            raise ValueError("channel_id deve ser uma string numérica.")
        if not isinstance(title, str) or not 1 <= len(title) <= 256:
            raise ValueError("Título inválido (1–256 caracteres).")
        if not isinstance(body, str) or not 1 <= len(body) <= 4096:
            raise ValueError("Texto inválido (1–4096 caracteres).")
    return records


class Titans(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default(), allowed_mentions=MENTIONS)
        self.tree = app_commands.CommandTree(self)
        self.target = None
        self.initialized = False
        self.system_channels = {}

    async def on_ready(self):
        if self.initialized:
            return
        self.initialized = True
        guild = self.get_guild(GUILD_ID) if GUILD_ID else (self.guilds[0] if len(self.guilds) == 1 else None)
        if guild is None:
            log.error("Configure DISCORD_GUILD_ID para selecionar um servidor autorizado.")
            return
        self.target = guild.id
        log.info("Bot online no servidor configurado: %s", guild.id)
        for channel in guild.text_channels:
            if guild.me and channel.permissions_for(guild.me).view_channel:
                log.info("Canal visível: %s (%s)", channel.name, channel.id)
        try:
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            self.system_channels = await ensure_system_structure(guild)
            records = load_publications()
            await self.retire_races(records)
            for record in records:
                try:
                    await self.publish(guild, record)
                except discord.HTTPException as exc:
                    log.warning("Publicação %s falhou: HTTP %s", record["id"], exc.status)
        except Exception:
            log.exception("Falha na inicialização ou sincronização; revise as configurações.")

    async def retire_races(self, records):
        """Remove only the two retired rule embeds previously posted by this bot."""
        channel = self.system_channels.get("racas")
        if channel is None or channel.id != 1577140735004909578:
            return
        retired = {"racas-11", "racas-12"} - {r["id"] for r in records}
        markers = {MARKER + key for key in retired}
        if not markers:
            return
        try:
            async for message in channel.history(limit=None):
                if (message.author.id == self.user.id and not message.content
                        and len(message.embeds) == 1 and not message.attachments
                        and message.embeds[0].footer.text in markers):
                    key = message.embeds[0].footer.text
                    await message.delete()
                    log.info("Publicação racial removida: %s", key)
            log.info("Retirada de raças concluída.")
        except discord.HTTPException as exc:
            log.warning("Retirada de raças falhou: HTTP %s", exc.status)

    async def publish(self, guild, record):
        channel_id = int(record["channel_id"])
        if guild.id != SYSTEM_GUILD_ID:
            log.warning("Publicação bloqueada: servidor não autorizado.")
            return
        if channel_id == 0 and record["id"].split("-", 1)[0] in ("afeicao", "racas"):
            channel = self.system_channels.get(record["id"].split("-", 1)[0])
            allowed = channel is not None
        else:
            channel = guild.get_channel(channel_id)
            allowed = channel_id in (SYSTEM_PUBLICATION_IDS | ALLOWED_CHANNELS)
        if not allowed or not isinstance(channel, discord.TextChannel):
            log.warning("Publicação %s bloqueada: canal não autorizado.", record["id"])
            return
        perms = channel.permissions_for(guild.me)
        if not all((perms.view_channel, perms.send_messages, perms.read_message_history, perms.embed_links)):
            log.warning("Publicação %s bloqueada: permissões insuficientes.", record["id"])
            return
        marker = MARKER + record["id"]
        embed = discord.Embed(title=record["title"], description=record["body"], colour=record.get("color", 0x00A9DB))
        gif_url = record.get("gif_url")
        if gif_url and re.fullmatch(r"https://media1?\.tenor\.com/[A-Za-z0-9_./-]+\.gif", gif_url):
            embed.set_image(url=gif_url)
        embed.set_footer(text=marker)
        existing = []
        async for message in channel.history(limit=None):
            if message.author.id == self.user.id and any(e.footer.text == marker for e in message.embeds):
                existing.append(message)
                if len(existing) > 1:
                    log.error("Publicação duplicada %s; nenhuma alteração efetuada.", record["id"])
                    return
        if existing:
            old = next(e for e in existing[0].embeds if e.footer.text == marker)
            if (old.title, old.description, old.colour, old.image.url) != (
                    embed.title, embed.description, embed.colour, embed.image.url):
                await existing[0].edit(embed=embed, allowed_mentions=MENTIONS)
        else:
            await channel.send(embed=embed, allowed_mentions=MENTIONS)
        log.info("Publicação sincronizada: %s (canal %s)", record["id"], channel.id)


bot = Titans()


@bot.tree.command(name="rolar", description="Rola dados, por exemplo 2d20+3")
@app_commands.guild_only()
async def rolar(interaction: discord.Interaction, dados: str):
    if interaction.guild_id != bot.target:
        return await interaction.response.send_message("Servidor não autorizado.", ephemeral=True)
    try:
        values, modifier, total = roll(dados)
    except ValueError as error:
        return await interaction.response.send_message(str(error), ephemeral=True)
    await interaction.response.send_message(
        f"Dados: {', '.join(map(str, values))} | Modificador: {modifier:+d} | **Total: {total}**",
        allowed_mentions=MENTIONS,
    )


@bot.tree.command(name="canais", description="Lista canais de texto visíveis ao bot e ao mestre")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
async def canais(interaction: discord.Interaction):
    if interaction.guild_id != bot.target or not interaction.permissions.manage_guild:
        return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
    lines = [
        f"#{c.name} — `{c.id}`" for c in interaction.guild.text_channels
        if c.permissions_for(interaction.guild.me).view_channel
        and c.permissions_for(interaction.user).view_channel
    ]
    import io
    await interaction.response.send_message(
        "Canais visíveis:", file=discord.File(io.BytesIO("\n".join(lines).encode("utf-8")), filename="canais.txt"),
        ephemeral=True, allowed_mentions=MENTIONS,
    )


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Configure DISCORD_TOKEN como variável privada antes de iniciar.")
    bot.run(token, log_handler=None)
