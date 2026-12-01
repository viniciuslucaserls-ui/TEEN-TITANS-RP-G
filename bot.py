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
SYSTEM_CHANNELS = (
    "combate", "classes", "atributos", "pericia", "evolução",
    "criação-skills", "criação-itens", "criação-química", "veiculos",
    "drogas", "defeitos", "ferimentos-condições", "fama",
)
LEGACY_CHANNEL_IDS = (
    1577134725485826091, 1577134728358662254, 1577134729436729494,
    1577134731009466488, 1577134732209164331, 1577134740237058058,
    1577134741335974040, 1577134742036422726, 1577134742996910212,
    1577134743986638960, 1577134744905322607, 1577134747212062872,
    1577134759208026224, 1577134759891570759, 1577134760621248574,
    1577134761107918933, 1577134762378657842, 1577134763452670084,
    1577134765075734559, 1577134765776048151, 1577134766438883389,
    1577134767223349268, 1577134777268576356, 1577134778912874569,
    1577134779827097800, 1577134780703703100, 1577134783002189924,
    1577134783736189160, 1577134784482775152, 1577134785233559662,
    1577134787381039204, 1577134788295532676,
)
LEGACY_SUFFIXES = tuple("SISTEMA — " + name for name in (
    "FUNDAMENTOS", "PERSONAGENS", "COMBATE", "EVOLUÇÃO",
    "RELACIONAMENTOS", "EQUIPAMENTOS", "REGISTROS",
))


async def ensure_system_structure(guild):
    """One-time migration; preserve all channels with content or uncertain history."""
    if not guild.me or not guild.me.guild_permissions.manage_channels:
        log.warning("ESTRUTURA: falta a permissão Gerenciar Canais.")
        return
    channels = await guild.fetch_channels()
    existing = [c for c in channels if isinstance(c, discord.CategoryChannel)
                and c.name == SYSTEM_CATEGORY]
    if existing:
        log.info("ESTRUTURA: categoria compacta já existe; nenhuma alteração automática.")
        return
    old_channels = [c for c in channels if isinstance(c, discord.TextChannel)
                    and c.id in LEGACY_CHANNEL_IDS]
    old_categories = {c.category_id for c in old_channels if c.category_id is not None}
    reason = "Reorganização do sistema solicitada pelo mestre"
    category = await guild.create_category(SYSTEM_CATEGORY, reason=reason)
    created = 0
    for name in SYSTEM_CHANNELS:
        channel = await guild.create_text_channel("⌘┊" + name, category=category, reason=reason)
        created += 1
        log.info("ESTRUTURA: canal novo: %s (%s)", channel.name, channel.id)
    # Only remove previous channels after the full replacement has been created.
    removed = preserved = 0
    for channel in old_channels:
        try:
            # The previous channel must still belong to an original system category.
            parent = next((c for c in channels if c.id == channel.category_id), None)
            if not parent or not any(parent.name.endswith(s) for s in LEGACY_SUFFIXES):
                preserved += 1
                continue
            perms = channel.permissions_for(guild.me)
            if not perms.view_channel or not perms.read_message_history or channel.threads:
                preserved += 1
                continue
            if await anext(channel.history(limit=1), None) is not None:
                preserved += 1
                continue
            if await anext(channel.archived_threads(limit=1), None) is not None:
                preserved += 1
                continue
            # Check private archived threads where possible; if this cannot be checked,
            # preserve the channel rather than risking content.
            if await anext(channel.archived_threads(limit=1, private=True), None) is not None:
                preserved += 1
                continue
            await channel.delete(reason=reason)
            removed += 1
        except (discord.HTTPException, TypeError) as exc:
            preserved += 1
            log.warning("ESTRUTURA: canal preservado por segurança: %s (%s)", channel.id, type(exc).__name__)
    categories_removed = 0
    current = await guild.fetch_channels()
    for old in current:
        if (isinstance(old, discord.CategoryChannel) and old.id in old_categories
                and any(old.name.endswith(s) for s in LEGACY_SUFFIXES)):
            try:
                if not any(getattr(c, "category_id", None) == old.id for c in current):
                    await old.delete(reason=reason)
                    categories_removed += 1
                else:
                    # Keep any old category containing preserved channels, without emoji.
                    plain_name = next(s for s in LEGACY_SUFFIXES if old.name.endswith(s))
                    await old.edit(name=plain_name + " - preservado", reason=reason)
            except discord.HTTPException:
                log.warning("ESTRUTURA: categoria antiga preservada: %s", old.id)
    log.info("ESTRUTURA: compactação concluída; novos=%s, antigos removidos=%s, preservados=%s, categorias antigas removidas=%s",
             created, removed, preserved, categories_removed)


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
            await ensure_system_structure(guild)
            for record in load_publications():
                await self.publish(guild, record)
        except Exception:
            log.exception("Falha na inicialização ou sincronização; revise as configurações.")

    async def publish(self, guild, record):
        channel_id = int(record["channel_id"])
        channel = guild.get_channel(channel_id)
        if channel_id not in ALLOWED_CHANNELS or not isinstance(channel, discord.TextChannel):
            log.warning("Publicação %s bloqueada: canal não autorizado.", record["id"])
            return
        perms = channel.permissions_for(guild.me)
        if not all((perms.view_channel, perms.send_messages, perms.read_message_history, perms.embed_links)):
            log.warning("Publicação %s bloqueada: permissões insuficientes.", record["id"])
            return
        marker = MARKER + record["id"]
        embed = discord.Embed(title=record["title"], description=record["body"], colour=0x00A9DB)
        embed.set_footer(text=marker)
        existing = []
        async for message in channel.history(limit=None):
            if message.author.id == self.user.id and any(e.footer.text == marker for e in message.embeds):
                existing.append(message)
                if len(existing) > 1:
                    log.error("Publicação duplicada %s; nenhuma alteração efetuada.", record["id"])
                    return
        if existing:
            if existing[0].embeds[0].to_dict() != embed.to_dict():
                await existing[0].edit(embed=embed, allowed_mentions=MENTIONS)
        else:
            await channel.send(embed=embed, allowed_mentions=MENTIONS)
        log.info("Publicação sincronizada: %s", record["id"])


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
