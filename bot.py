"""TEEN TITANS RP/G: publicação de regras aprovadas e rolagens."""
import asyncio
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path

import discord
from discord import app_commands

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("titans")
ROOT = Path(__file__).resolve().parent
MENTIONS = discord.AllowedMentions.none()
USER_MENTIONS = discord.AllowedMentions(users=True, everyone=False, roles=False)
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
                          1577137206533816373, 1577137207448178689, 1577140737064304784,
                          1577137208375386213, 1577137209172299881,
                          1577137210048905276, 1577137213970579476}
GENERAL_CHANNEL_ID = 1576941283195490346
CONTROL_CHANNEL_NAME = "🔒┊controle-bot"
CONTROL_PANEL_MARKER = MARKER + "painel-controle"
RACES_CHANNEL_ID = 1577140735004909578
CLASSES_CHANNEL_ID = 1577137205841887283
MODEL_CHANNEL_ID = 1577140737064304784
NUDGE_TIMEOUT_SECONDS = 3 * 3600
NUDGE_REPLY_DELAY_SECONDS = 30
NUDGE_CHECK_INTERVAL_SECONDS = 15
NUDGE_MESSAGES = (
    "Ei {member}, vi aqui que você ainda não mandou sua ficha em {enviar_ficha}! "
    "A gente quer muito que você faça seu personagem — dá uma olhada em {racas}, {classes} e {modelo} "
    "(e cuidado pra não ficar careca antes dos 30 👀).",
    "Alô {member}! Sua ficha ainda não apareceu lá em {enviar_ficha} 😅 "
    "Queremos muito ver seu personagem na Torre T! Passa em {racas}, {classes}, pega o {modelo} e manda lá — "
    "antes que a calvície dos 30 chegue primeiro!",
    "Psiu, {member}! Ainda estamos esperando sua ficha em {enviar_ficha}! "
    "A gente quer muito que você participe do RP. Confere {racas}, {classes} e o {modelo} pra montar seu Titã "
    "(lembrando: quem não faz ficha fica careca antes dos 30 👀).",
)
AFFECTION_CHANNEL = "⌘┊afeição"
RACE_CHANNEL = "⌘┊raças"
SHEET_CATEGORY = "『 FICHA 』"
SHEET_CHANNELS = ("modelo", "reservar-aparencia", "enviar-ficha", "enviar-skills", "enviar-criações")
EXISTING_APPEARANCE_ID = 1576993130907963412


async def ensure_system_structure(guild):
    """Resolve approved channels individually; ignore unrelated channel types.
    Provisioning is finished, so do not recreate deleted channels on startup.
    """
    if guild.id != SYSTEM_GUILD_ID:
        return {}
    result = {}
    for key, channel_id in (("afeicao", 1577139976611700736), ("racas", 1577140735004909578)):
        try:
            channel = guild.get_channel(channel_id)
            if channel is None:
                channel = await guild.fetch_channel(channel_id)
            if isinstance(channel, discord.TextChannel) and channel.guild.id == guild.id:
                result[key] = channel
                log.info("ESTRUTURA: canal confirmado: %s (%s)", channel.name, channel.id)
            else:
                log.warning("ESTRUTURA: canal aprovado não é de texto: %s", channel_id)
        except (discord.HTTPException, discord.InvalidData) as exc:
            log.warning("ESTRUTURA: canal indisponível %s: %s", channel_id, type(exc).__name__)
    # The master explicitly requested the skill creation channel.
    # Resolve the current system category from the cached guild categories.
    try:
        categories = [c for c in guild.categories if c.name == SYSTEM_CATEGORY]
        if len(categories) == 1:
            category = categories[0]
            matches = [c for c in category.text_channels if c.name == "⌘┊criação-skills"]
            if len(matches) == 1:
                result["skills"] = matches[0]
            elif not matches:
                result["skills"] = await guild.create_text_channel(
                    "⌘┊criação-skills", category=category,
                    reason="Canal de criação de skills solicitado pelo mestre")
            else:
                log.warning("ESTRUTURA: canal de skills ambíguo.")
            if "skills" in result:
                log.info("ESTRUTURA: canal de skills confirmado (%s)", result["skills"].id)
        else:
            log.warning("ESTRUTURA: categoria SISTEMAS ausente ou ambígua.")
    except discord.HTTPException:
        log.exception("ESTRUTURA: não foi possível configurar o canal de skills.")
    # Exhaustion rules: only the explicitly requested channel, within SISTEMAS.
    try:
        categories = [c for c in guild.categories if c.name == SYSTEM_CATEGORY]
        if len(categories) == 1:
            category = categories[0]
            matches = [c for c in category.text_channels if c.name == "⌘┊rompendo-limites"]
            if len(matches) == 1:
                result["limites"] = matches[0]
            elif not matches:
                result["limites"] = await guild.create_text_channel(
                    "⌘┊rompendo-limites", category=category,
                    reason="Canal de exaustão solicitado pelo mestre")
            else:
                log.warning("ESTRUTURA: canal rompendo-limites ambíguo.")
            if "limites" in result:
                log.info("ESTRUTURA: canal rompendo-limites confirmado (%s)", result["limites"].id)
        else:
            log.warning("ESTRUTURA: categoria SISTEMAS ausente ou ambígua.")
    except discord.HTTPException:
        log.exception("ESTRUTURA: não foi possível configurar rompendo-limites.")
    # History is an explicitly requested character-creation channel.
    try:
        category = guild.get_channel(1577140736397152387)
        if category is None:
            category = await guild.fetch_channel(1577140736397152387)
        if isinstance(category, discord.CategoryChannel) and category.guild.id == guild.id:
            matches = [c for c in category.text_channels if c.name == "⌘┊história"]
            if len(matches) == 1:
                result["historia"] = matches[0]
            elif not matches:
                result["historia"] = await guild.create_text_channel(
                    "⌘┊história", category=category,
                    reason="Canal de história solicitado pelo mestre")
            else:
                log.warning("ESTRUTURA: canal de história ambíguo.")
            if "historia" in result:
                log.info("ESTRUTURA: canal de história confirmado (%s)", result["historia"].id)
            sheet_matches = [c for c in category.text_channels if "enviar-ficha" in c.name.lower()]
            if len(sheet_matches) == 1:
                result["enviar_ficha"] = sheet_matches[0]
                log.info("ESTRUTURA: canal enviar-ficha confirmado (%s)", result["enviar_ficha"].id)
        else:
            log.warning("ESTRUTURA: categoria FICHA indisponível.")
    except (discord.HTTPException, discord.InvalidData):
        log.exception("ESTRUTURA: não foi possível configurar história.")
    if "enviar_ficha" not in result:
        fallback = [c for c in guild.text_channels if "enviar-ficha" in c.name.lower()]
        if len(fallback) == 1:
            result["enviar_ficha"] = fallback[0]
            log.info("ESTRUTURA: canal enviar-ficha encontrado (%s)", result["enviar_ficha"].id)
    try:
        geral = guild.get_channel(GENERAL_CHANNEL_ID)
        if geral is None:
            geral = await guild.fetch_channel(GENERAL_CHANNEL_ID)
        if isinstance(geral, discord.TextChannel) and geral.guild.id == guild.id:
            result["geral"] = geral
            log.info("ESTRUTURA: canal geral confirmado: %s (%s)", geral.name, geral.id)
    except (discord.HTTPException, discord.InvalidData) as exc:
        log.warning("ESTRUTURA: canal geral indisponível %s: %s", GENERAL_CHANNEL_ID, type(exc).__name__)
    return result



async def ensure_roleplay_structure(guild):
    """Create only the requested RP categories and their text channels."""
    if guild.id != SYSTEM_GUILD_ID:
        return
    plan = (
        ("『 GOTHAM CITY 』", ("ruas-escuras", "becos", "praça-central",
         "área-residencial", "the-narrows", "clube-iceberg", "amusement-mile",
         "esgotos-e-túneis-subterrâneos")),
        ("『 TORRE T 』", ("entrada", "corredores", "cozinha", "sala-de-descanso",
         "sala-de-reunião", "garagem", "laboratório", "sala-de-treinamento")),
        ("『 DORMITÓRIOS 』", ("corredores-dos-quartos",)),
    )
    reason = "Canais de roleplay solicitados pelo mestre"
    for category_name, names in plan:
        try:
            matches = [c for c in guild.categories if c.name == category_name]
            if len(matches) > 1:
                log.warning("ROLEPLAY: categoria ambígua: %s", category_name)
                continue
            if matches:
                category = matches[0]
            elif category_name == "『 DORMITÓRIOS 』":
                bottom = max((c.position for c in guild.categories), default=-1) + 1
                category = await guild.create_category(category_name, position=bottom, reason=reason)
            else:
                category = await guild.create_category(category_name, reason=reason)
            log.info("ROLEPLAY: categoria confirmada: %s (%s)", category.name, category.id)
            for name in names:
                full_name = "⌘┊" + name
                existing = [c for c in category.text_channels if c.name == full_name]
                if len(existing) > 1:
                    log.warning("ROLEPLAY: canal ambíguo: %s / %s", category_name, full_name)
                    continue
                try:
                    channel = existing[0] if existing else await guild.create_text_channel(
                        full_name, category=category, reason=reason)
                    confirmed = await guild.fetch_channel(channel.id)
                    if (isinstance(confirmed, discord.TextChannel)
                            and confirmed.guild.id == guild.id
                            and confirmed.category_id == category.id
                            and confirmed.name == full_name):
                        log.info("ROLEPLAY: canal confirmado: %s / %s (%s)", category_name, full_name, channel.id)
                    else:
                        log.warning("ROLEPLAY: canal não confirmado: %s / %s", category_name, full_name)
                except (discord.HTTPException, discord.InvalidData):
                    log.exception("ROLEPLAY: falha no canal %s / %s", category_name, full_name)
        except (discord.HTTPException, discord.InvalidData):
            log.exception("ROLEPLAY: falha na categoria %s", category_name)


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


class SendGeneralModal(discord.ui.Modal, title="Enviar mensagem no Geral"):
    mensagem = discord.ui.TextInput(
        label="Mensagem",
        style=discord.TextStyle.paragraph,
        placeholder="Digite o que o bot vai falar no geral...",
        max_length=2000,
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        client = interaction.client
        if interaction.guild_id != client.target or not interaction.permissions.manage_guild:
            return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
        guild = interaction.guild
        channel = client.system_channels.get("geral") or (guild.get_channel(GENERAL_CHANNEL_ID) if guild else None)
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("Canal geral não encontrado.", ephemeral=True)
        text = self.mensagem.value.strip()
        if not text:
            return await interaction.response.send_message("Mensagem vazia.", ephemeral=True)
        try:
            await channel.send(text, allowed_mentions=USER_MENTIONS)
            await interaction.response.send_message(f"✅ Enviado em {channel.mention}!", ephemeral=True)
        except discord.HTTPException as exc:
            await interaction.response.send_message(f"Falha ao enviar: HTTP {exc.status}", ephemeral=True)


class ControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="💬 Enviar no Geral",
        style=discord.ButtonStyle.primary,
        custom_id="titans:send_geral",
    )
    async def send_geral(self, interaction: discord.Interaction, button: discord.ui.Button):
        client = interaction.client
        if interaction.guild_id != client.target or not interaction.permissions.manage_guild:
            return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
        await interaction.response.send_modal(SendGeneralModal())


class Titans(discord.Client):
    def __init__(self, enable_members=True):
        intents = discord.Intents.default()
        intents.members = enable_members
        super().__init__(intents=intents, allowed_mentions=MENTIONS)
        self.tree = app_commands.CommandTree(self)
        self.target = None
        self.initialized = False
        self.system_channels = {}
        self.sheet_authors = set()
        self.current_nudge_target = None
        self.current_nudge_at = 0.0
        self.next_nudge_at = 0.0
        self.nudged_in_cycle = set()
        self.last_nudged_at = {}
        self.nudge_task = None

    async def setup_hook(self):
        self.add_view(ControlPanelView())

    async def ensure_control_panel(self, guild):
        if guild.id != SYSTEM_GUILD_ID:
            return
        try:
            matches = [c for c in guild.text_channels if c.name == CONTROL_CHANNEL_NAME]
            if len(matches) == 1:
                channel = matches[0]
            elif not matches:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(view_channel=False),
                }
                if guild.me:
                    overwrites[guild.me] = discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        embed_links=True,
                        read_message_history=True,
                    )
                channel = await guild.create_text_channel(
                    CONTROL_CHANNEL_NAME,
                    overwrites=overwrites,
                    reason="Área privada de controle em tempo real do bot",
                )
            else:
                log.warning("PAINEL: canal de controle ambíguo.")
                return
            self.system_channels["controle"] = channel
            embed = discord.Embed(
                title="TEEN TITANS  /  CONTROLE DO BOT",
                description=(
                    "Use o botão abaixo para enviar mensagens em tempo real no canal "
                    f"<#{GENERAL_CHANNEL_ID}>.\n\n"
                    "Você também pode usar `/falar` em qualquer canal (só você vê a confirmação)."
                ),
                colour=0x00A9DB,
            )
            embed.set_footer(text=CONTROL_PANEL_MARKER)
            existing = None
            async for message in channel.history(limit=50):
                if message.author.id == self.user.id and any(
                        e.footer.text == CONTROL_PANEL_MARKER for e in message.embeds):
                    existing = message
                    break
            if existing is None:
                await channel.send(embed=embed, view=ControlPanelView(), allowed_mentions=MENTIONS)
                log.info("PAINEL: painel de controle criado em %s (%s).", channel.name, channel.id)
            else:
                await existing.edit(embed=embed, view=ControlPanelView(), allowed_mentions=MENTIONS)
                log.info("PAINEL: painel de controle confirmado em %s (%s).", channel.name, channel.id)
        except discord.HTTPException as exc:
            log.warning("PAINEL: não foi possível configurar o painel de controle: HTTP %s", exc.status)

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
            self.system_channels = await ensure_system_structure(guild)
            await ensure_roleplay_structure(guild)
            # One-off message explicitly requested by the master.
            try:
                from datetime import datetime, timezone
                expires = datetime(2026, 12, 11, 3, 0, tzinfo=timezone.utc)
                if guild.id == SYSTEM_GUILD_ID and datetime.now(timezone.utc) < expires:
                    channel = self.system_channels.get("geral") or guild.get_channel(GENERAL_CHANNEL_ID)
                    if isinstance(channel, discord.TextChannel):
                        content = "Por que está rindo Saki?"
                        after = discord.Object(id=1580638221958647819)
                        sent = None
                        async for message in channel.history(limit=None, after=after):
                            if message.author.id == self.user.id and message.content == content:
                                sent = message
                                break
                        if sent is None:
                            sent = await channel.send(content, allowed_mentions=MENTIONS)
                        verified = await channel.fetch_message(sent.id)
                        if verified.content == content:
                            log.info("REVOLUCAO-YCARUS: confirmado (canal %s, mensagem %s)", channel.id, sent.id)
                        else:
                            log.warning("REVOLUCAO-YCARUS: conteúdo não confirmado.")
            except Exception:
                log.exception("REVOLUCAO-YCARUS: falha; continuando.")
            records = load_publications()
            for record in sorted(records, key=lambda r: (0 if r["id"].startswith("limites-") else 1 if r["id"].startswith(("historia-", "modelo-", "evolucao-", "itens-", "condicoes-", "skills-")) else 2)):
                try:
                    await self.publish(guild, record)
                except Exception:
                    log.exception("Publicação %s falhou; continuando.", record["id"])
            await self.retire_races(records)
            await self.ensure_control_panel(guild)
            if self.intents.members:
                await self.load_sheet_authors()
                if self.nudge_task is None or self.nudge_task.done():
                    self.nudge_task = asyncio.create_task(self.nudge_loop(guild))
            else:
                log.warning("BOAS-VINDAS/COBRANÇA: pausadas; Server Members Intent indisponível. Publicações e dados continuam ativos.")
            try:
                self.tree.copy_global_to(guild=guild)
                await self.tree.sync(guild=guild)
            except discord.HTTPException:
                log.exception("Sincronização dos comandos falhou; publicações preservadas.")
        except Exception:
            log.exception("Falha na inicialização ou sincronização; revise as configurações.")

    async def load_sheet_authors(self):
        channel = self.system_channels.get("enviar_ficha")
        if channel is None:
            log.warning("COBRANÇA: canal enviar-ficha não encontrado.")
            return
        try:
            authors = set()
            async for message in channel.history(limit=None):
                if not message.author.bot:
                    authors.add(message.author.id)
            self.sheet_authors = authors
            log.info("COBRANÇA: %s membro(s) já enviaram mensagem em enviar-ficha.", len(authors))
        except discord.HTTPException as exc:
            log.warning("COBRANÇA: falha ao ler histórico de enviar-ficha: HTTP %s", exc.status)

    async def on_member_join(self, member):
        if member.bot or member.guild.id != SYSTEM_GUILD_ID:
            return
        geral = self.system_channels.get("geral") or member.guild.get_channel(GENERAL_CHANNEL_ID)
        if not isinstance(geral, discord.TextChannel):
            return
        enviar_ficha = self.system_channels.get("enviar_ficha")
        enviar_ref = enviar_ficha.mention if enviar_ficha else "#enviar-ficha"
        welcome = (
            f"Bem-vindo(a) à Torre T, {member.mention}! ⚡\n\n"
            f"**Mini tutorial para montar seu personagem:**\n"
            f"1️⃣ Leia as raças em <#{RACES_CHANNEL_ID}>.\n"
            f"2️⃣ Escolha sua classe em <#{CLASSES_CHANNEL_ID}>.\n"
            f"3️⃣ Pegue o modelo de ficha em <#{MODEL_CHANNEL_ID}>.\n"
            f"4️⃣ Preencha tudo e envie sua ficha em {enviar_ref}!\n\n"
            f"E já fica o aviso: **se não fizer a ficha, vai ficar careca antes dos 30.** 👀"
        )
        try:
            await geral.send(welcome, allowed_mentions=USER_MENTIONS)
            self.last_nudged_at[member.id] = time.monotonic()
            log.info("BOAS-VINDAS: tutorial enviado para %s (%s).", member.name, member.id)
        except discord.HTTPException as exc:
            log.warning("BOAS-VINDAS: falha ao enviar tutorial: HTTP %s", exc.status)

    async def on_message(self, message):
        if message.author.bot or message.guild is None or message.guild.id != SYSTEM_GUILD_ID:
            return
        enviar_ficha = self.system_channels.get("enviar_ficha")
        if enviar_ficha is not None and message.channel.id == enviar_ficha.id:
            self.sheet_authors.add(message.author.id)
            if self.current_nudge_target == message.author.id:
                self.current_nudge_target = None
                self.next_nudge_at = time.monotonic() + NUDGE_REPLY_DELAY_SECONDS
                log.info("COBRANÇA: %s enviou ficha; próximo aviso liberado.", message.author.id)
            return
        if message.channel.id == GENERAL_CHANNEL_ID and self.current_nudge_target == message.author.id:
            self.current_nudge_target = None
            self.next_nudge_at = time.monotonic() + NUDGE_REPLY_DELAY_SECONDS
            log.info("COBRANÇA: %s respondeu no geral; próximo aviso liberado.", message.author.id)

    async def nudge_loop(self, guild):
        await asyncio.sleep(60)
        while not self.is_closed():
            try:
                await asyncio.sleep(NUDGE_CHECK_INTERVAL_SECONDS)
                geral = self.system_channels.get("geral") or guild.get_channel(GENERAL_CHANNEL_ID)
                enviar_ficha = self.system_channels.get("enviar_ficha")
                if not isinstance(geral, discord.TextChannel) or enviar_ficha is None:
                    continue
                perms = geral.permissions_for(guild.me) if guild.me else None
                if not perms or not (perms.view_channel and perms.send_messages):
                    continue
                now = time.monotonic()
                if self.current_nudge_target is not None:
                    member = guild.get_member(self.current_nudge_target)
                    if member is None or self.current_nudge_target in self.sheet_authors:
                        self.current_nudge_target = None
                    elif now - self.current_nudge_at >= NUDGE_TIMEOUT_SECONDS:
                        log.info("COBRANÇA: %s ignorou por 3h; passando para outra pessoa.", self.current_nudge_target)
                        self.current_nudge_target = None
                    else:
                        continue
                if now < self.next_nudge_at:
                    continue
                pending = [m for m in guild.members if not m.bot and m.id not in self.sheet_authors]
                if not pending:
                    continue
                candidates = [
                    m for m in pending
                    if m.id not in self.nudged_in_cycle
                    and (now - self.last_nudged_at.get(m.id, -1e9)) >= NUDGE_TIMEOUT_SECONDS
                ]
                if not candidates:
                    if all(m.id in self.nudged_in_cycle for m in pending):
                        self.nudged_in_cycle.clear()
                        candidates = [
                            m for m in pending
                            if (now - self.last_nudged_at.get(m.id, -1e9)) >= NUDGE_TIMEOUT_SECONDS
                        ]
                    if not candidates:
                        continue
                target = secrets.choice(candidates)
                text = secrets.choice(NUDGE_MESSAGES).format(
                    member=target.mention,
                    enviar_ficha=enviar_ficha.mention,
                    racas=f"<#{RACES_CHANNEL_ID}>",
                    classes=f"<#{CLASSES_CHANNEL_ID}>",
                    modelo=f"<#{MODEL_CHANNEL_ID}>",
                )
                await geral.send(text, allowed_mentions=USER_MENTIONS)
                self.current_nudge_target = target.id
                self.current_nudge_at = now
                self.last_nudged_at[target.id] = now
                self.nudged_in_cycle.add(target.id)
                log.info("COBRANÇA: aviso enviado para %s (%s).", target.name, target.id)
            except asyncio.CancelledError:
                break
            except Exception:
                log.exception("COBRANÇA: erro no loop de avisos; continuando.")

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
        if record["id"] == "skills-01" and channel_id == 1577137209172299881:
            channel = self.system_channels.get("skills")
            allowed = channel is not None
        elif channel_id == 0 and record["id"].split("-", 1)[0] in ("afeicao", "racas", "historia", "limites"):
            channel = self.system_channels.get(record["id"].split("-", 1)[0])
            allowed = channel is not None
        else:
            allowed = channel_id in (SYSTEM_PUBLICATION_IDS | ALLOWED_CHANNELS)
            channel = guild.get_channel(channel_id) if allowed else None
            if allowed and channel is None:
                channel = await guild.fetch_channel(channel_id)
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
                message = await existing[0].edit(embed=embed, allowed_mentions=MENTIONS)
                action = "editada"
            else:
                message = existing[0]
                action = "inalterada"
        else:
            message = await channel.send(embed=embed, allowed_mentions=MENTIONS)
            action = "criada"
        confirmed = await channel.fetch_message(message.id)
        if not any(e.footer.text == marker and (e.description or "").strip() == record["body"].strip() and e.title == record["title"]
                   for e in confirmed.embeds):
            raise RuntimeError("Conteúdo publicado não corresponde ao registro.")
        log.info("Publicação sincronizada: %s (canal %s, mensagem %s, %s, conteúdo confirmado)",
                 record["id"], channel.id, message.id, action)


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


@bot.tree.command(name="falar", description="Envia uma mensagem instantânea como o bot no geral ou em outro canal")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(mensagem="Texto que o bot vai enviar", canal="Canal de destino (padrão: geral)")
async def falar(interaction: discord.Interaction, mensagem: str, canal: discord.TextChannel | None = None):
    client = interaction.client
    if interaction.guild_id != client.target or not interaction.permissions.manage_guild:
        return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
    target_channel = canal or client.system_channels.get("geral") or interaction.guild.get_channel(GENERAL_CHANNEL_ID)
    if not isinstance(target_channel, discord.TextChannel):
        return await interaction.response.send_message("Canal de destino não encontrado.", ephemeral=True)
    text = mensagem.strip()
    if not text:
        return await interaction.response.send_message("Mensagem vazia.", ephemeral=True)
    try:
        await target_channel.send(text, allowed_mentions=USER_MENTIONS)
        await interaction.response.send_message(f"✅ Enviado em {target_channel.mention}!", ephemeral=True)
    except discord.HTTPException as exc:
        await interaction.response.send_message(f"Falha ao enviar: HTTP {exc.status}", ephemeral=True)


@bot.tree.command(name="painel", description="Abre o botão de envio em tempo real para o geral")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
async def painel(interaction: discord.Interaction):
    client = interaction.client
    if interaction.guild_id != client.target or not interaction.permissions.manage_guild:
        return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
    await interaction.response.send_message(
        f"Clique no botão abaixo para mandar mensagem em tempo real em <#{GENERAL_CHANNEL_ID}>:",
        view=ControlPanelView(),
        ephemeral=True,
    )


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Configure DISCORD_TOKEN como variável privada antes de iniciar.")
    try:
        bot.run(token, log_handler=None)
    except discord.PrivilegedIntentsRequired:
        log.warning("Discord negou Server Members Intent; iniciando em modo de publicações e dados.")
        commands = bot.tree.get_commands()
        bot = Titans(enable_members=False)
        for command in commands:
            bot.tree.add_command(command)
        bot.run(token, log_handler=None)
