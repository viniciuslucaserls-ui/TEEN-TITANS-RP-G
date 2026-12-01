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


SYSTEM_STRUCTURE = (
    ("📘 SISTEMA — FUNDAMENTOS", ("introdução-ao-sistema", "regras-gerais", "atributos", "perícias", "testes-e-dados")),
    ("🧬 SISTEMA — PERSONAGENS", ("criação-de-personagem", "raças", "classes", "especializações", "origens", "superpoderes", "fraquezas")),
    ("⚔️ SISTEMA — COMBATE", ("regras-de-combate", "ações-e-reações", "movimentação", "ataques-e-defesas", "danos-e-condições", "ferimentos-e-morte")),
    ("⬆️ SISTEMA — EVOLUÇÃO", ("níveis-e-experiência", "talentos", "evolução-de-poderes", "treinamento", "limites-e-despertar")),
    ("💜 SISTEMA — RELACIONAMENTOS", ("afeição", "habilidades-conjuntas", "rivalidades")),
    ("🎒 SISTEMA — EQUIPAMENTOS", ("armas", "armaduras", "tecnologia", "itens-e-acessórios")),
    ("📋 SISTEMA — REGISTROS", ("atualizações-do-sistema", "rolagem-de-dados")),
)


async def ensure_system_structure(guild):
    """Create missing system channels without deleting, moving or editing existing channels."""
    if not guild.me or not guild.me.guild_permissions.manage_channels:
        log.warning("ESTRUTURA: falta a permissão Gerenciar Canais.")
        return
    categories_created = channels_created = channels_found = failures = 0
    for name, names in SYSTEM_STRUCTURE:
        try:
            matches = [c for c in guild.categories if c.name.casefold() == name.casefold()]
            if len(matches) > 1:
                log.warning("ESTRUTURA: categoria ambígua, ignorada: %s", name)
                failures += 1
                continue
            if matches:
                category = matches[0]
            else:
                category = await guild.create_category(name, reason="Estrutura do sistema aprovada pelo mestre")
                categories_created += 1
                log.info("ESTRUTURA: categoria criada: %s", name)
            for channel_name in names:
                try:
                    if any(c.name.casefold() == channel_name.casefold() for c in category.text_channels):
                        channels_found += 1
                        continue
                    channel = await guild.create_text_channel(
                        channel_name, category=category, reason="Estrutura do sistema aprovada pelo mestre"
                    )
                    channels_created += 1
                    log.info("ESTRUTURA: canal criado: %s (%s)", channel.name, channel.id)
                except discord.HTTPException as exc:
                    failures += 1
                    log.warning("ESTRUTURA: falha no canal %s: HTTP %s", channel_name, exc.status)
        except discord.HTTPException as exc:
            failures += 1
            log.warning("ESTRUTURA: falha na categoria %s: HTTP %s", name, exc.status)
    log.info("ESTRUTURA: concluída; categorias novas=%s, canais novos=%s, existentes=%s, falhas=%s",
             categories_created, channels_created, channels_found, failures)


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
        f"🎲 Dados: {', '.join(map(str, values))} | Modificador: {modifier:+d} | **Total: {total}**",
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
