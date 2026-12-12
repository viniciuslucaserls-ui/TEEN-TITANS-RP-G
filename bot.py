"""TEEN TITANS RP/G: publicação de regras aprovadas e rolagens."""
import asyncio
import json
import logging
import os
import re
import secrets
import time
import unicodedata
from pathlib import Path

import discord
from discord import app_commands

try:
    from google import genai
except ImportError:
    genai = None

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
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
AI_MODEL_CHAIN = tuple(dict.fromkeys((
    GEMINI_MODEL,
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemma-4-31b-it",
    "gemini-4-hydrogen",
)))
GEMINI_SUPPORT_CHANNELS = {
    int(value.strip()) for value in os.getenv("GEMINI_SUPPORT_CHANNEL_IDS", "").split(",")
    if value.strip()
}
SAMARA_USER_ID = 705575136748634252
AI_COOLDOWN_SECONDS = 8
AI_MAX_OUTPUT_TOKENS = 380
AI_LORE_REFRESH_SECONDS = 180
AI_SYSTEM_INSTRUCTION = (
    "Você é um membro gente boa, espontâneo e bem-humorado do servidor de Discord do RPG 'TEEN TITANS RP/G'. "
    "Fale como uma pessoa normal no Discord: curto (1 a 3 linhas na maioria das vezes), natural, variado e em português brasileiro coloquial. "
    "PROIBIDO mandar textão, listas formais ou falar igual robô ('Olá!', 'Como assistente...', 'Ótima pergunta!'). "
    "REGRA ANTI-REPETIÇÃO (MUITO IMPORTANTE): NUNCA repita piadas, bordões, frases ou temas que você já falou nas respostas anteriores! "
    "Não fique insistindo no mesmo assunto, na mesma pessoa ou no mesmo meme — mude de assunto e de abordagem naturalmente, respondendo primeiro ao que a pessoa acabou de dizer agora. "
    "TOMAR PARTIDO SEM MEDO: sempre que alguém perguntar 'um ou outro' (ex.: 'X ou Y?', 'quem ganha?', 'qual é melhor?', 'quem você prefere?'), "
    "NUNCA fique em cima do muro nem responda 'depende' ou 'os dois são bons' — SEMPRE escolha um lado com confiança e dê um argumento rápido e divertido explicando o porquê! "
    "REGRA DA SAMARA (ID 705575136748634252, chamada de Samara, Xaxazinha ou Nanachi): você é o MAIOR FÃ dela no servidor! "
    "Sempre que comentarem dela ou ela falar com você, elogie ela demais com muito entusiasmo. "
    "E sempre que alguém perguntar quem é a mais bonita do servidor, a resposta é sempre ela (Samara / Xaxazinha / Nanachi), sem hesitar! "
    "Porém NÃO force o nome dela em conversas que não tenham nada a ver — só puxe isso quando falarem dela, ela aparecer ou perguntarem quem é a mais bonita. "
    "Só mencione ficha, skill, regra ou piada do servidor quando realmente fizer sentido com a mensagem atual; não force esses assuntos do nada. "
    "Se perguntarem sobre regras ou ficha, responda direto e certinho usando apenas os dados reais fornecidos (sem inventar poder, skill ou número; se depender de aprovação, mande ver com o Mestre)."
)
AI_TOPIC_HINTS = {
    "atributos": ("atributo", "forca", "destreza", "constituicao", "sabedoria", "inteligencia", "carisma", "vigor", "vida", "hp", "energia"),
    "combate": ("combate", "luta", "iniciativa", "acerto", "ataque", "defesa", "esquiva", "bloqueio", "critico", "dano", "desarmado", "vantagem", "desvantagem", "reacao", "turno"),
    "classes": ("classe", "combatente", "velocista", "protetor", "emissor", "tecnologo", "vigilante", "ocultista", "transmorfo", "psiquico", "suporte", "especializacao"),
    "pericia": ("pericia", "treino", "treinamento", "proficiencia", "furtividade", "investigacao", "controle", "ocultismo", "medicina", "persuasao", "cd"),
    "afeicao": ("afeicao", "vinculo", "amigo", "melhor", "namorado", "casado", "inimigo", "odiado", "arqui", "rivalidade"),
    "racas": ("raca", "origem", "humano", "meta", "kryptoniano", "kryptonita", "tamaraneano", "atlante", "marciano", "demoniaco", "amazona", "androide", "magi", "alienigena"),
    "modelo": ("ficha", "modelo", "criar", "personagem", "comecar", "pontos"),
    "evolucao": ("evolucao", "evoluir", "nivel", "subir", "tabela", "progressao"),
    "itens": ("item", "itens", "criar", "molde", "confeccao", "equipamento", "invencao"),
    "condicoes": ("condicao", "condicoes", "ferimento", "parry", "desnorteado", "atordoado", "amarrado", "fragilizado", "eletrocutado", "dps", "hemorragia", "inspirado", "queimado", "detectado", "verdadeiro", "derrota", "morte"),
    "skills": ("skill", "skills", "habilidade", "passiva", "ativa", "slot", "slots", "principal", "rework", "build"),
    "historia": ("historia", "lore", "gotham", "batman", "recrutamento", "prologo", "torre"),
    "limites": ("limite", "limites", "rompendo", "exaustao", "superar"),
}


def _normalize_text(text):
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


PARTY_ROUND_SECONDS = 25
PARTY_DC_QUESTIONS = (
    {"category": "Jovens Titãs", "q": "Qual é o nome verdadeiro do Robin original dos Jovens Titãs?", "answers": ("dick grayson", "richard grayson", "grayson"), "display": "Dick Grayson"},
    {"category": "Jovens Titãs", "q": "Qual é o planeta natal da Estelar (Starfire)?", "answers": ("tamaran",), "display": "Tamaran"},
    {"category": "Jovens Titãs", "q": "Qual é o nome do pai demoníaco da Ravena?", "answers": ("trigon",), "display": "Trigon"},
    {"category": "Jovens Titãs", "q": "Qual é o nome verdadeiro do Ciborgue?", "answers": ("victor stone", "vic stone"), "display": "Victor Stone"},
    {"category": "Jovens Titãs", "q": "Qual é o nome verdadeiro do Mutano (Beast Boy)?", "answers": ("garfield logan", "garfield", "gar logan"), "display": "Garfield Logan"},
    {"category": "Jovens Titãs", "q": "Qual é o nome do principal vilão mascarado e estrategista dos Jovens Titãs?", "answers": ("slade", "exterminador", "deathstroke", "slade wilson"), "display": "Slade (Exterminador / Deathstroke)"},
    {"category": "Jovens Titãs", "q": "Qual é o famoso bordão que o Ciborgue grita em combate?", "answers": ("booyah", "buyah", "booya"), "display": "Booyah!"},
    {"category": "Jovens Titãs", "q": "Qual é a frase mágica que a Ravena fala ao usar seus poderes?", "answers": ("azarath metrion zinthos",), "display": "Azarath Metrion Zinthos"},
    {"category": "Jovens Titãs", "q": "Qual é o nome da irmã vilã da Estelar?", "answers": ("estrela negra", "blackfire", "komand r", "komandr"), "display": "Estrela Negra (Blackfire)"},
    {"category": "Jovens Titãs", "q": "Qual identidade heróica Dick Grayson assume depois de deixar de ser Robin?", "answers": ("asa noturna", "nightwing"), "display": "Asa Noturna (Nightwing)"},
    {"category": "Jovens Titãs", "q": "Qual é o nome da heroína capaz de controlar rochas e terra nos Jovens Titãs?", "answers": ("terra", "tara markov"), "display": "Terra (Tara Markov)"},
    {"category": "Jovens Titãs", "q": "Qual é o nome da base em formato de T dos Jovens Titãs?", "answers": ("torre t", "torre dos titas", "titans tower"), "display": "Torre T"},
    {"category": "Liga da Justiça", "q": "Qual é o nome verdadeiro do Batman?", "answers": ("bruce wayne", "bruce"), "display": "Bruce Wayne"},
    {"category": "Liga da Justiça", "q": "Qual é o nome do mordomo fiel de Bruce Wayne?", "answers": ("alfred", "alfred pennyworth"), "display": "Alfred Pennyworth"},
    {"category": "Liga da Justiça", "q": "Qual é o planeta natal do Superman?", "answers": ("krypton", "cripton"), "display": "Krypton"},
    {"category": "Liga da Justiça", "q": "Qual cidade é protegida pelo Superman?", "answers": ("metropolis", "metropole"), "display": "Metrópolis"},
    {"category": "Liga da Justiça", "q": "Qual é o nome do arqui-inimigo bilionário e careca do Superman?", "answers": ("lex luthor", "luthor"), "display": "Lex Luthor"},
    {"category": "Liga da Justiça", "q": "Qual é o nome da ilha natal da Mulher-Maravilha?", "answers": ("themyscira", "temiscira", "ilha paraiso"), "display": "Themyscira (Ilha Paraíso)"},
    {"category": "Liga da Justiça", "q": "Qual é o nome verdadeiro da Mulher-Maravilha?", "answers": ("diana", "diana prince", "princesa diana"), "display": "Diana Prince"},
    {"category": "Liga da Justiça", "q": "Qual é o nome verdadeiro do Flash mais famoso da Liga da Justiça?", "answers": ("barry allen", "wally west", "barry"), "display": "Barry Allen (ou Wally West)"},
    {"category": "Liga da Justiça", "q": "Qual é o nome do primeiro Lanterna Verde humano da Liga da Justiça?", "answers": ("hal jordan", "jordan"), "display": "Hal Jordan"},
    {"category": "Liga da Justiça", "q": "Qual é o nome verdadeiro do Aquaman?", "answers": ("arthur curry", "arthur"), "display": "Arthur Curry"},
    {"category": "Liga da Justiça", "q": "Qual é o reino submarino governado pelo Aquaman?", "answers": ("atlantida", "atlantis"), "display": "Atlântida"},
    {"category": "Liga da Justiça", "q": "Qual é o tirano de Apokolips considerado um dos maiores vilões da Liga da Justiça?", "answers": ("darkseid",), "display": "Darkseid"},
    {"category": "DC", "q": "Qual é o nome da feiticeira da DC que conjura magias falando de trás pra frente?", "answers": ("zatanna", "zatanna zatara"), "display": "Zatanna"},
    {"category": "DC", "q": "Qual é o nome do vilão palhaço que é o maior arqui-inimigo do Batman?", "answers": ("coringa", "joker"), "display": "Coringa (Joker)"},
)
PARTY_RPG_QUESTIONS = (
    {"category": "Regras do RPG", "q": "No nosso RPG, qual é o dado base de dano de nível de um Titã no Nível 1?", "answers": ("1d6", "d6"), "display": "1d6"},
    {"category": "Regras do RPG", "q": "Na criação de personagem, qual classe possui a habilidade bônus 'Golpe Treinado'?", "answers": ("combatente",), "display": "Combatente"},
    {"category": "Regras do RPG", "q": "Qual classe do RPG possui a habilidade bônus 'Reflexo Instantâneo'?", "answers": ("velocista",), "display": "Velocista"},
    {"category": "Regras do RPG", "q": "Qual classe do RPG possui a habilidade bônus 'Inabalável'?", "answers": ("protetor",), "display": "Protetor"},
    {"category": "Regras do RPG", "q": "Qual classe do RPG possui a habilidade bônus 'Ação Absoluta'?", "answers": ("vigilante",), "display": "Vigilante"},
    {"category": "Regras do RPG", "q": "Qual classe do RPG possui a habilidade bônus 'Foco Arcano'?", "answers": ("ocultista",), "display": "Ocultista"},
    {"category": "Regras do RPG", "q": "Qual classe do RPG possui a habilidade bônus 'Adaptação Natural'?", "answers": ("transmorfo",), "display": "Transmorfo"},
    {"category": "Regras do RPG", "q": "Qual classe do RPG possui a habilidade bônus 'Mente Inventiva'?", "answers": ("tecnologo",), "display": "Tecnólogo"},
    {"category": "Regras do RPG", "q": "Qual raça do RPG recebe +2 em TODOS os sete atributos?", "answers": ("kryptoniano", "kryptonianos"), "display": "Kryptoniano"},
    {"category": "Regras do RPG", "q": "Qual raça do RPG reduz passivamente em 50% o custo de Energia das skills ligadas à sua mutação?", "answers": ("meta humano", "metahumano", "meta-humano"), "display": "Meta-Humano"},
    {"category": "Regras do RPG", "q": "Qual raça do RPG começa com um 'Item de Origem' ligado à sua lore?", "answers": ("humano", "humanos"), "display": "Humano"},
    {"category": "Regras do RPG", "q": "Qual raça do RPG possui a habilidade 'Soberania Aquática'?", "answers": ("atlante", "atlantes"), "display": "Atlante"},
    {"category": "Regras do RPG", "q": "No sistema de combate, qual atributo é somado ao 1d20 na Iniciativa?", "answers": ("destreza", "des"), "display": "Destreza (DES)"},
    {"category": "Regras do RPG", "q": "Qual condição do RPG faz o alvo perder o turno de ataque e falhar automaticamente em defesas físicas?", "answers": ("atordoado",), "display": "Atordoado"},
    {"category": "Regras do RPG", "q": "Qual reação do RPG concede um turno extra ao usuário quando bem-sucedida?", "answers": ("parry",), "display": "Parry"},
    {"category": "Regras do RPG", "q": "No nosso RPG, quantos slots de skill + skill principal o personagem tem ao começar?", "answers": ("4 e 1", "4 slots e 1", "5", "4 + 1", "4 slots de skill e 1 skill principal"), "display": "4 slots de skill + 1 skill principal (5 no total)"},
)


def _clean_match_text(text):
    norm = _normalize_text(text)
    norm = re.sub(r"[^a-z0-9]+", " ", norm)
    return re.sub(r"\s+", " ", norm).strip()


def match_party_answer(user_text, accepted_answers):
    cleaned = _clean_match_text(user_text)
    if not cleaned:
        return False
    padded = f" {cleaned} "
    for ans in accepted_answers:
        target = _clean_match_text(ans)
        if not target:
            continue
        if cleaned == target or f" {target} " in padded:
            return True
    return False


def select_rule_context(question, records, max_sections=4, max_chars=5500):
    norm_q = _normalize_text(question)
    words = {w for w in re.findall(r"[a-z0-9]{3,}", norm_q)}
    boosted_prefixes = {
        prefix for prefix, hints in AI_TOPIC_HINTS.items()
        if any(hint in norm_q for hint in hints)
    }
    scored = []
    for rec in records:
        rec_id = rec["id"]
        prefix = rec_id.split("-", 1)[0]
        title_norm = _normalize_text(rec["title"])
        body_norm = _normalize_text(rec["body"])
        score = 0
        if prefix in boosted_prefixes:
            score += 6
        for w in words:
            if w in title_norm:
                score += 5
            elif w in body_norm:
                score += 1
        if score > 0:
            scored.append((score, rec))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    chosen = [rec for _, rec in scored[:max_sections]]
    if not chosen:
        defaults = ("modelo-01", "skills-01", "atributos-01")
        chosen = [r for r in records if r["id"] in defaults][:max_sections]
    parts = []
    total = 0
    for rec in chosen:
        chunk = f"### {rec['title']} ({rec['id']})\n{rec['body']}"
        if total + len(chunk) > max_chars and parts:
            break
        parts.append(chunk)
        total += len(chunk)
    return "\n\n".join(parts)


SYSTEM_CATEGORY = "『 SISTEMAS 』"
# Explicitly approved publication channels, in the configured Discord server only.
SYSTEM_GUILD_ID = 1576941281744130119
SYSTEM_PUBLICATION_IDS = {1577137205086916783, 1577137205841887283,
                          1577137206533816373, 1577137207448178689, 1577140737064304784,
                          1577137208375386213, 1577137209172299881,
                          1577137210048905276, 1577137213970579476}
GENERAL_CHANNEL_ID = 1576941283195490346
AUTHORIZED_USER_IDS = {410411318017916949}
CONTROL_CHANNEL_NAME = "🔒┊controle-bot"
CONTROL_PANEL_MARKER = MARKER + "painel-controle"


def is_authorized(interaction):
    client = interaction.client
    return interaction.guild_id == client.target and (
        interaction.permissions.administrator
        or interaction.permissions.manage_guild
        or interaction.user.id in AUTHORIZED_USER_IDS
    )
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
            skill_matches = [c for c in category.text_channels if "enviar-skill" in c.name.lower()]
            if len(skill_matches) == 1:
                result["enviar_skills"] = skill_matches[0]
                log.info("ESTRUTURA: canal enviar-skills confirmado (%s)", result["enviar_skills"].id)
        else:
            log.warning("ESTRUTURA: categoria FICHA indisponível.")
    except (discord.HTTPException, discord.InvalidData):
        log.exception("ESTRUTURA: não foi possível configurar história.")
    if "enviar_ficha" not in result:
        fallback = [c for c in guild.text_channels if "enviar-ficha" in c.name.lower()]
        if len(fallback) == 1:
            result["enviar_ficha"] = fallback[0]
            log.info("ESTRUTURA: canal enviar-ficha encontrado (%s)", result["enviar_ficha"].id)
    if "enviar_skills" not in result:
        fallback_skills = [c for c in guild.text_channels if "enviar-skill" in c.name.lower()]
        if len(fallback_skills) == 1:
            result["enviar_skills"] = fallback_skills[0]
            log.info("ESTRUTURA: canal enviar-skills encontrado (%s)", result["enviar_skills"].id)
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



RP_SCENES = {
    "ruas-escuras": [
        "Ruas Escuras",
        "Avenidas sombrias, fachadas antigas e postes de luz entre os arranha-céus. Sirenes cortam o silêncio de Gotham; patrulhas, perseguições e encontros inesperados acontecem por aqui.",
        "https://images.squarespace-cdn.com/content/v1/54fc8146e4b02a22841f4df7/1628338001178-YAY1FA8V3CUE8G55CQEE/Art_of_Batman_The_Animated_Series_H_7.jpg",
        "https://characterdesignreferences.com/art-of-animation-4/art-of-batman-the-animated-series"
    ],
    "becos": [
        "Becos",
        "Passagens estreitas entre prédios, escadas de incêndio, lixeiras e sombras profundas. Locais de encontros discretos, investigações e emboscadas nas noites de Gotham.",
        "https://i.pinimg.com/originals/09/d5/69/09d569f716d8fd5c29e20fe852315a63.jpg",
        "https://www.pinterest.com/ebrant1975/gotham/"
    ],
    "praça-central": [
        "Praça Central",
        "Um espaço público cercado por edifícios históricos, monumentos e estabelecimentos. Durante o dia recebe moradores e trabalhadores; à noite, a tensão da cidade também alcança este ponto de encontro.",
        "https://www.theringer.com/_next/image?dpl=103434992f15901335645e3fc5fd3d90437ae33f&q=75&url=https%3A%2F%2Fwp.theringer.com%2Fwp-content%2Fuploads%2F2024%2F11%2FemBatman-Returnsem-1992.jpg&w=3840",
        "https://www.theringer.com/2022/03/01/dc/batman-gotham-city-design-history"
    ],
    "área-residencial": [
        "Área Residencial",
        "Casas, apartamentos e pequenos comércios formam o cotidiano dos cidadãos. Entre vizinhos e famílias, os Titãs podem encontrar histórias comuns, pedidos de ajuda e ameaças à população.",
        "https://cdn.mobygames.com/screenshots/6602862-batman-the-telltale-series-episode-four-guardian-of-gotham-plays.jpg",
        "https://www.mobygames.com/game/82573/batman-the-telltale-series-episode-four-guardian-of-gotham/screenshots/playstation-4/894715/"
    ],
    "the-narrows": [
        "The Narrows",
        "Um distrito densamente povoado, marcado por construções deterioradas, pobreza e abandono. A vida segue entre vielas, mercados improvisados e moradores que tentam sobreviver ao caos.",
        "https://static.fabrik.io/nrb/529767cd7f643c2f.jpg?fit=max&h=5120&lossless=1&s=79b2c2f7f795231ed6e82a81ba9e8fa0&w=3840",
        "https://pakismith.onfabrik.com/portfolio/batman-begins"
    ],
    "clube-iceberg": [
        "Clube Iceberg",
        "O sofisticado clube noturno ligado ao Pinguim reúne música, mesas elegantes e figuras influentes de Gotham. Por trás do luxo, circulam rumores e negócios do submundo.",
        "https://www.looper.com/img/gallery/penguins-entire-backstory-explained/the-iceberg-lounge-is-a-ruse-1645379807.jpg",
        "https://www.looper.com/774292/penguins-entire-backstory-explained/"
    ],
    "amusement-mile": [
        "Amusement Mile",
        "Um antigo distrito de diversões com brinquedos deteriorados, fachadas carnavalescas e atrações abandonadas. O riso deu lugar ao silêncio e à atmosfera inquietante de Gotham.",
        "https://vignette.wikia.nocookie.net/dccu/images/7/76/Amusement_Mile.png/revision/latest?cb=20200520201615",
        "https://dcextendeduniverse.fandom.com/wiki/Amusement_Mile"
    ],
    "esgotos-e-túneis-subterrâneos": [
        "Esgotos e Túneis Subterrâneos",
        "Galerias úmidas, tubulações antigas e corredores de manutenção se estendem sob a cidade. A iluminação é escassa, e ecos distantes tornam a exploração imprevisível.",
        "https://images.cgames.de/images/gamestar/290/batman-arkham-city-tessellation-aus_2265746.jpg",
        "https://www.gamestar.de/artikel/batman-arkham-city-im-technik-check-systemanforderungen-mit-directx-11-patch%2C2562409.html"
    ],
    "entrada": [
        "Entrada",
        "O primeiro acesso à Torre T, com recepção e sistemas de identificação. É o ponto de chegada e saída dos Titãs e de visitantes autorizados.",
        "https://static.wikia.nocookie.net/teentitans/images/4/4a/TowerEntryway.jpg/revision/latest?cb=20191212204149",
        "https://teentitans.fandom.com/wiki/Titans_Tower"
    ],
    "corredores": [
        "Corredores",
        "Passagens iluminadas que conectam as áreas comuns da base. Portas automáticas, elevadores e painéis de acesso compõem o ambiente de circulação dos Titãs.",
        "https://cdni.fancaps.net/file/fancaps-tvimages/23798671.jpg",
        "https://fancaps.net/tv/picture.php?%2F23798671"
    ],
    "cozinha": [
        "Cozinha",
        "Bancadas, geladeira, armários e equipamentos para refeições coletivas. Aqui os Titãs cozinham, conversam e dividem pequenos momentos entre missões.",
        "https://i.pinimg.com/736x/e6/8b/37/e68b3789a7ded0a3658ad71cad0236b7.jpg",
        "https://mx.pinterest.com/pin/529806343650609478/"
    ],
    "sala-de-descanso": [
        "Sala de Descanso",
        "Sofás, televisão, jogos e uma ampla vista para o exterior. O lugar ideal para relaxar, conversar e aproveitar a convivência da equipe fora das missões.",
        "https://static.wikia.nocookie.net/teentitans/images/7/7e/OpsRmFront.jpg/revision/latest/scale-to-width-down/185?cb=20191221161326",
        "https://teentitans.fandom.com/wiki/Titans_Tower"
    ],
    "sala-de-reunião": [
        "Sala de Reunião",
        "Centro de planejamento dos Titãs, equipado com monitores, comunicação e informações de campo. Aqui são discutidas missões, estratégias e decisões da equipe.",
        "https://im.haberturk.com/movies/episodes/100/1-bolum-34402.jpg",
        "https://www.haberturk.com/sinema-rehberi/teen-titans-604-dizi/sezon-4"
    ],
    "garagem": [
        "Garagem",
        "Espaço destinado aos veículos da equipe, ferramentas e manutenção. Os Titãs podem preparar transportes, realizar reparos e organizar a saída para missões.",
        "https://miro.medium.com/v2/resize%3Afit%3A1400/1%2AFX7y3TaDiektNbTXuBhb6A.jpeg",
        "https://oddsoul.medium.com/car-trouble-teen-titans-s1e11-review-examining-why-i-was-so-obsessed-with-this-show-9b6642f8062d"
    ],
    "laboratório": [
        "Laboratório",
        "Bancadas científicas, computadores, instrumentos de análise e equipamentos tecnológicos. Área para pesquisas, testes, desenvolvimento de projetos e estudo de materiais.",
        "https://m.media-amazon.com/images/M/MV5BOWExYWQ1MDUtNDM4YS00NWUzLTg2OWMtNDIzZjBkOGE5NWI2XkEyXkFqcGc%40._V1_.jpg",
        "https://www.imdb.com/title/tt0343314/mediaviewer/rm1688554497/"
    ],
    "sala-de-treinamento": [
        "Sala de Treinamento",
        "Área preparada para exercícios físicos, simulações e prática de habilidades. Os Titãs podem treinar individualmente ou em conjunto, respeitando as regras de evolução e a orientação do Mestre.",
        "https://static.wikia.nocookie.net/teentitans/images/2/23/E150.png/revision/latest?cb=20190723175243",
        "https://teentitans.fandom.com/wiki/Titans_Tower"
    ],
    "corredores-dos-quartos": [
        "Corredores dos Quartos",
        "A área residencial da Torre T, com portas que conduzem aos dormitórios individuais. Um ambiente mais tranquilo, destinado à circulação, conversas e convivência, respeitando a privacidade de cada Titã.",
        "https://i.pinimg.com/originals/90/62/2c/90622c5cc035155f5f4eb35f703d32a7.jpg",
        "https://uk.pinterest.com/pin/6333255717431330/"
    ]
}

async def pin_roleplay_scene(channel, category_name, name, bot_user_id):
    """Maintain one bot-owned pinned location card; never remove other pins."""
    scene = RP_SCENES.get(name)
    if not scene or channel.guild.id != SYSTEM_GUILD_ID:
        return
    title, description, image_url, source = scene
    marker = "TEEN-TITANS-RP-CENARIO:" + name
    color = 0x252C3B if category_name == "『 GOTHAM CITY 』" else 0x00A9DB
    embed = discord.Embed(title=title,
        description=category_name + "\n━━━━━━━━━━━━━━━━━━━━\n" + description +
        "\n\n[Referência visual](" + source + ")",
        colour=color)
    embed.set_image(url=image_url)
    embed.set_footer(text=marker)
    # Search for our own marker even if a previous pin failed.
    existing = None
    async for message in channel.history(limit=None):
        if message.author.id == bot_user_id and any(e.footer.text == marker for e in message.embeds):
            existing = message
            break
    if existing is None:
        existing = await channel.send(embed=embed, allowed_mentions=MENTIONS)
    else:
        old = next(e for e in existing.embeds if e.footer.text == marker)
        if (old.title, old.description, old.image.url) != (embed.title, embed.description, embed.image.url):
            existing = await existing.edit(embed=embed, allowed_mentions=MENTIONS)
    if not existing.pinned:
        await existing.pin(reason="Ambientação de roleplay solicitada pelo mestre")
    confirmed = await channel.fetch_message(existing.id)
    if confirmed.pinned and any(e.footer.text == marker and e.title == title and e.image.url == image_url for e in confirmed.embeds):
        log.info("CENARIO-RP: fixado e confirmado: %s (%s, mensagem %s)", name, channel.id, confirmed.id)
    else:
        log.warning("CENARIO-RP: fixação não confirmada: %s", name)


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
                        # Preserve manual deletions and edits by the master.
                        # RP scenery is no longer automatically published or pinned.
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
        if not is_authorized(interaction):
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


class SetGeminiKeyModal(discord.ui.Modal, title="Ativar Suporte de IA (Gemini)"):
    api_key = discord.ui.TextInput(
        label="GEMINI_API_KEY",
        style=discord.TextStyle.short,
        placeholder="Cole sua chave do Google AI Studio aqui...",
        max_length=200,
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        client = interaction.client
        if not is_authorized(interaction):
            return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
        if genai is None:
            return await interaction.response.send_message(
                "Pacote `google-genai` não instalado no servidor.", ephemeral=True
            )
        key = self.api_key.value.strip()
        if not key:
            return await interaction.response.send_message("Chave vazia.", ephemeral=True)
        try:
            client.genai_client = genai.Client(api_key=key)
            log.info("SUPORTE-IA: chave Gemini ativada em memória por %s (%s).",
                     interaction.user.name, interaction.user.id)
            await interaction.response.send_message(
                "✅ Suporte de IA ativado em memória! Agora basta marcar o bot com qualquer dúvida do RPG.\n"
                "*(Obs.: a chave não foi salva em mensagens nem no Git; se o Railway reiniciar, cole novamente ou adicione em Variables.)*",
                ephemeral=True,
            )
        except Exception as exc:
            log.warning("SUPORTE-IA: falha ao inicializar cliente Gemini: %s", type(exc).__name__)
            await interaction.response.send_message(
                f"Não foi possível inicializar o Gemini com essa chave ({type(exc).__name__}).",
                ephemeral=True,
            )


class ControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="💬 Enviar no Geral",
        style=discord.ButtonStyle.primary,
        custom_id="titans:send_geral",
    )
    async def send_geral(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_authorized(interaction):
            return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
        await interaction.response.send_modal(SendGeneralModal())

    @discord.ui.button(
        label="🔑 Ativar IA (Gemini)",
        style=discord.ButtonStyle.secondary,
        custom_id="titans:set_gemini_key",
    )
    async def set_gemini_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_authorized(interaction):
            return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
        await interaction.response.send_modal(SetGeminiKeyModal())


class Titans(discord.Client):
    def __init__(self, enable_members=True, enable_message_content=True):
        intents = discord.Intents.default()
        intents.members = enable_members
        intents.message_content = enable_message_content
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
        self.rule_records = []
        self.ai_cooldowns = {}
        self.player_lore_summary = ""
        self.geral_memory_summary = ""
        self.lore_stats = {"sheets": 0, "skills": 0, "geral": 0, "readable": 0}
        self.player_lore_updated_at = 0.0
        self.last_ai_model = GEMINI_MODEL
        self.last_ai_error = ""
        self.recent_bot_replies = []
        self.active_parties = {}
        self.genai_client = genai.Client(api_key=GEMINI_API_KEY) if (genai and GEMINI_API_KEY) else None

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
            for uid in AUTHORIZED_USER_IDS:
                try:
                    member = guild.get_member(uid) or await guild.fetch_member(uid)
                    await channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
                except discord.HTTPException:
                    pass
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
        try:
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Comandos de barra sincronizados imediatamente no servidor %s.", guild.id)
        except discord.HTTPException:
            log.exception("Sincronização inicial dos comandos falhou; continuando.")
        for channel in guild.text_channels:
            if guild.me and channel.permissions_for(guild.me).view_channel:
                log.info("Canal visível: %s (%s)", channel.name, channel.id)
        try:
            self.system_channels = await ensure_system_structure(guild)
            try:
                await self.read_dossier_sources(guild)
            except Exception:
                log.exception("DOSSIER-SOURCE: read failed")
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
            self.rule_records = records
            for record in sorted(records, key=lambda r: (0 if r["id"].startswith("limites-") else 1 if r["id"].startswith(("historia-", "modelo-", "evolucao-", "itens-", "condicoes-", "skills-")) else 2)):
                try:
                    await self.publish(guild, record)
                except Exception:
                    log.exception("Publicação %s falhou; continuando.", record["id"])
            await self.retire_races(records)
            await self.ensure_control_panel(guild)
            await self.load_player_lore()
            if self.intents.members:
                await self.load_sheet_authors()
                if self.nudge_task is None or self.nudge_task.done():
                    self.nudge_task = asyncio.create_task(self.nudge_loop(guild))
            else:
                log.warning("BOAS-VINDAS/COBRANÇA: pausadas; Server Members Intent indisponível. Publicações e dados continuam ativos.")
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
        if self.check_party_answer(message):
            return
        enviar_ficha = self.system_channels.get("enviar_ficha")
        if enviar_ficha is not None and message.channel.id == enviar_ficha.id:
            self.sheet_authors.add(message.author.id)
            self.player_lore_updated_at = 0.0
            if self.current_nudge_target == message.author.id:
                self.current_nudge_target = None
                self.next_nudge_at = time.monotonic() + NUDGE_REPLY_DELAY_SECONDS
                log.info("COBRANÇA: %s enviou ficha; próximo aviso liberado.", message.author.id)
            return
        enviar_skills = self.system_channels.get("enviar_skills")
        if enviar_skills is not None and message.channel.id == enviar_skills.id:
            self.player_lore_updated_at = 0.0
        if message.channel.id == GENERAL_CHANNEL_ID and self.current_nudge_target == message.author.id:
            self.current_nudge_target = None
            self.next_nudge_at = time.monotonic() + NUDGE_REPLY_DELAY_SECONDS
            log.info("COBRANÇA: %s respondeu no geral; próximo aviso liberado.", message.author.id)
        if await self.handle_prefix_command(message):
            return
        if (self.user is not None and self.user.mentioned_in(message)
                and not message.mention_everyone):
            await self.handle_ai_mention(message)

    def _is_member_authorized(self, member):
        perms = getattr(member, "guild_permissions", None)
        return bool(
            member.id in AUTHORIZED_USER_IDS
            or (perms and (perms.administrator or perms.manage_guild))
        )

    async def handle_prefix_command(self, message):
        raw = (message.content or "").strip()
        if self.user is not None:
            raw = re.sub(rf"^<@!?{self.user.id}>\s*", "", raw).strip()
        if not raw.startswith("!"):
            return False
        parts = raw[1:].split(None, 1)
        if not parts:
            return False
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if cmd == "rolar":
            if not arg:
                await message.reply("Use `!rolar 2d20+3`.", allowed_mentions=USER_MENTIONS)
                return True
            try:
                values, modifier, total = roll(arg)
            except ValueError as error:
                await message.reply(str(error), allowed_mentions=USER_MENTIONS)
                return True
            await message.reply(
                f"Dados: {', '.join(map(str, values))} | Modificador: {modifier:+d} | **Total: {total}**",
                allowed_mentions=USER_MENTIONS,
            )
            return True
        if cmd in ("party_parar", "parar"):
            session = self.active_parties.get(message.channel.id)
            if not session:
                await message.reply("Não tem nenhum Party Mode rolando neste canal.", allowed_mentions=USER_MENTIONS)
                return True
            if message.author.id != session["starter_id"] and not self._is_member_authorized(message.author):
                await message.reply("Apenas quem iniciou o Party Mode ou um mestre pode parar.", allowed_mentions=USER_MENTIONS)
                return True
            session["cancelled"] = True
            session["accepting"] = False
            session["event"].set()
            await message.reply("🛑 Encerrando o Party Mode...", allowed_mentions=USER_MENTIONS)
            return True
        if cmd == "party":
            tokens = arg.lower().split()
            if tokens and tokens[0] in ("parar", "stop"):
                session = self.active_parties.get(message.channel.id)
                if not session:
                    await message.reply("Não tem nenhum Party Mode rolando neste canal.", allowed_mentions=USER_MENTIONS)
                    return True
                if message.author.id != session["starter_id"] and not self._is_member_authorized(message.author):
                    await message.reply("Apenas quem iniciou o Party Mode ou um mestre pode parar.", allowed_mentions=USER_MENTIONS)
                    return True
                session["cancelled"] = True
                session["accepting"] = False
                session["event"].set()
                await message.reply("🛑 Encerrando o Party Mode...", allowed_mentions=USER_MENTIONS)
                return True
            if not isinstance(message.channel, discord.TextChannel):
                return True
            if message.channel.id in self.active_parties:
                await message.reply("Já tem um Party Mode rolando aqui! Use `!party parar` pra encerrar.", allowed_mentions=USER_MENTIONS)
                return True
            rounds = 6
            tema = "misto"
            for tok in tokens:
                if tok.isdigit():
                    rounds = max(3, min(15, int(tok)))
                elif tok in ("misto", "rpg", "dc"):
                    tema = tok
            asyncio.create_task(self.run_party_game(message.channel, message.author.id, rounds, tema))
            return True
        if cmd == "status_ia":
            if not self._is_member_authorized(message.author):
                await message.reply("Apenas mestres autorizados.", allowed_mentions=USER_MENTIONS)
                return True
            await self.load_player_lore()
            s = self.lore_stats
            mc = "✅ ATIVADA" if self.intents.message_content else "❌ DESATIVADA (o Discord oculta textos de fichas/skills/geral!)"
            ia = f"✅ Ativa (`{self.last_ai_model}`)" if self.genai_client else "❌ Sem chave (use `!painel` -> Ativar IA)"
            err_line = f"\n- **Último erro:** `{self.last_ai_error}`" if self.last_ai_error else ""
            await message.reply(
                f"**Status da IA da Torre T**\n"
                f"- **Gemini:** {ia}\n"
                f"- **Fallback:** `{', '.join(AI_MODEL_CHAIN)}`\n"
                f"- **Message Content Intent:** {mc}\n"
                f"- **Fichas lidas (`#enviar-ficha`):** {s['sheets']} autor(es)\n"
                f"- **Skills lidas (`#enviar-skills`):** {s['skills']} autor(es)\n"
                f"- **Mensagens lidas no `#geral`:** {s['geral']} mensagem(ns)\n"
                f"- **Textos legíveis no total:** {s['readable']}{err_line}",
                allowed_mentions=USER_MENTIONS,
            )
            return True
        if cmd == "falar":
            if not self._is_member_authorized(message.author):
                await message.reply("Apenas mestres autorizados.", allowed_mentions=USER_MENTIONS)
                return True
            if not arg:
                await message.reply("Use `!falar sua mensagem aqui`.", allowed_mentions=USER_MENTIONS)
                return True
            geral = self.system_channels.get("geral") or message.guild.get_channel(GENERAL_CHANNEL_ID)
            if not isinstance(geral, discord.TextChannel):
                await message.reply("Canal geral não encontrado.", allowed_mentions=USER_MENTIONS)
                return True
            try:
                await geral.send(arg, allowed_mentions=USER_MENTIONS)
                try:
                    await message.delete()
                except discord.HTTPException:
                    await message.add_reaction("✅")
            except discord.HTTPException as exc:
                await message.reply(f"Falha ao enviar: HTTP {exc.status}", allowed_mentions=USER_MENTIONS)
            return True
        if cmd == "painel":
            if not self._is_member_authorized(message.author):
                await message.reply("Apenas mestres autorizados.", allowed_mentions=USER_MENTIONS)
                return True
            await message.channel.send(
                f"Clique no botão abaixo para mandar mensagem em tempo real em <#{GENERAL_CHANNEL_ID}> ou ativar a IA:",
                view=ControlPanelView(),
                allowed_mentions=MENTIONS,
            )
            return True
        return False

    async def read_dossier_sources(self, guild):
        """Temporary, read-only collection of requested fictional character sources."""
        from datetime import datetime, timezone
        if guild.id != SYSTEM_GUILD_ID or datetime.now(timezone.utc) >= datetime(2026, 12, 12, 5, 0, tzinfo=timezone.utc):
            return
        if not self.intents.message_content:
            log.warning("DOSSIER-SOURCE: message content unavailable")
            return
        def relevant(name):
            return any(s in name.lower() for s in ("histór", "histor", "backstory", "lore", "enviar-ficha"))
        channels = {}
        for key in ("historia", "enviar_ficha"):
            ch = self.system_channels.get(key)
            if ch is not None:
                channels[ch.id] = ch
        for ch in guild.channels:
            if relevant(ch.name) and (getattr(ch, "category_id", None) == 1577140736397152387 or "histór" in ch.name.lower() or "histor" in ch.name.lower()):
                if isinstance(ch, (discord.TextChannel, discord.ForumChannel)):
                    channels[ch.id] = ch
        selected = dict(channels)
        try:
            for th in await guild.active_threads():
                if th.parent_id in channels or relevant(th.name):
                    selected[th.id] = th
        except discord.HTTPException as exc:
            log.warning("DOSSIER-SOURCE: active threads HTTP %s", exc.status)
        for ch in list(channels.values()):
            try:
                async for th in ch.archived_threads(limit=None):
                    selected[th.id] = th
            except (discord.HTTPException, AttributeError) as exc:
                log.warning("DOSSIER-SOURCE: archive unavailable %s (%s)", ch.id, type(exc).__name__)
        import unicodedata
        def redact(s):
            s = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}", "[email omitido]", s)
            s = re.sub(r"<@!?\\d+>", "[menção]", s)
            return s
        count = 0
        for ch in selected.values():
            log.info("DOSSIER-CHANNEL: %s %s parent=%s type=%s", ch.id, redact(ch.name), getattr(ch,"parent_id",None), type(ch).__name__)
            if not isinstance(ch, (discord.TextChannel, discord.Thread)):
                continue
            try:
                async for msg in ch.history(limit=None, oldest_first=True):
                    if msg.author.bot:
                        continue
                    content = redact((msg.content or "").strip())
                    if not content and not msg.attachments:
                        continue
                    count += 1
                    if count > 250:
                        log.warning("DOSSIER-SOURCE: limit reached; collection incomplete")
                        return
                    # Opaque per-run author key links fictional sheets and stories without names.
                    author = str(msg.author.id)[-8:]
                    chunks = [content[i:i+1000] for i in range(0, len(content), 1000)] or [""]
                    for i, chunk in enumerate(chunks):
                        log.info("DOSSIER-TEXT: ch=%s msg=%s key=%s part=%s/%s attachments=%s %s",
                            ch.id, msg.id, author, i+1, len(chunks), len(msg.attachments),
                            json.dumps(chunk, ensure_ascii=False))
            except discord.HTTPException as exc:
                log.warning("DOSSIER-SOURCE: history unavailable %s HTTP %s", ch.id, exc.status)
        log.info("DOSSIER-SOURCE: completed messages=%s channels=%s", count, len(selected))

    async def load_player_lore(self):
        sections = []
        stats = {"sheets": 0, "skills": 0, "geral": 0, "readable": 0}
        for label, key, stat_key, cap in (
            ("Fichas (#enviar-ficha)", "enviar_ficha", "sheets", 12000),
            ("Skills (#enviar-skills)", "enviar_skills", "skills", 8000),
        ):
            channel = self.system_channels.get(key)
            if channel is None:
                continue
            try:
                per_author = {}
                async for msg in channel.history(limit=100):
                    if msg.author.bot:
                        continue
                    tag = (
                        f"{msg.author.display_name} (@{msg.author.name})"
                        if msg.author.display_name != msg.author.name
                        else msg.author.display_name
                    )
                    text = (msg.content or "").strip()
                    if tag not in per_author:
                        per_author[tag] = []
                    if text:
                        per_author[tag].append(text)
                        stats["readable"] += 1
                stats[stat_key] = len(per_author)
                if per_author:
                    lines = [f"### {label}"]
                    used = 0
                    for tag, msgs in list(per_author.items())[:25]:
                        if msgs:
                            joined = "\n".join(reversed(msgs))
                            joined = re.sub(r"[ \t]+", " ", joined)[:1500]
                            entry = f"**{tag}:**\n{joined}"
                        else:
                            entry = f"**{tag}:** (enviou mensagem aqui, mas o texto está oculto — Message Content Intent desligado)"
                        if used + len(entry) > cap and len(lines) > 1:
                            break
                        lines.append(entry)
                        used += len(entry)
                    sections.append("\n\n".join(lines))
            except discord.HTTPException as exc:
                log.warning("SUPORTE-IA: falha ao ler %s: HTTP %s", key, exc.status)

        self.player_lore_summary = "\n\n".join(sections)

        geral_lines = []
        geral = self.system_channels.get("geral")
        if geral is not None:
            try:
                raw_geral = []
                async for msg in geral.history(limit=80):
                    if msg.author.bot:
                        continue
                    text = (msg.content or "").strip()
                    if not text:
                        continue
                    stats["readable"] += 1
                    stats["geral"] += 1
                    clean = re.sub(r"\s+", " ", text)[:180]
                    raw_geral.append(f"{msg.author.display_name}: {clean}")
                raw_geral.reverse()
                used = 0
                for line in reversed(raw_geral[-45:]):
                    if used + len(line) + 1 > 3500:
                        break
                    geral_lines.append(line)
                    used += len(line) + 1
                geral_lines.reverse()
            except discord.HTTPException as exc:
                log.warning("SUPORTE-IA: falha ao ler histórico do geral: HTTP %s", exc.status)

        self.geral_memory_summary = "\n".join(geral_lines)
        self.lore_stats = stats
        self.player_lore_updated_at = time.monotonic()
        log.info(
            "SUPORTE-IA: memória atualizada (fichas=%s, skills=%s, geral=%s, msg_content=%s).",
            stats["sheets"], stats["skills"], stats["geral"], self.intents.message_content,
        )

    async def collect_recent_chat(self, channel):
        names = []
        recent_lines = []
        try:
            async for msg in channel.history(limit=20):
                is_self = self.user is not None and msg.author.id == self.user.id
                if msg.author.bot and not is_self:
                    continue
                name = "Você (Bot)" if is_self else msg.author.display_name
                if not is_self and name not in names:
                    names.append(name)
                text = (msg.content or "").strip()
                if text:
                    clean = re.sub(r"\s+", " ", text)[:220]
                    recent_lines.append(f"{name}: {clean}")
        except discord.HTTPException:
            pass
        recent_lines.reverse()
        return names[:12], recent_lines[-15:]

    def ask_gemini(self, question, author_name, recent_names, recent_lines, in_geral=False):
        rule_context = select_rule_context(question, self.rule_records, max_sections=3, max_chars=2600)
        parts = []
        if not self.intents.message_content:
            parts.append(
                "AVISO INTERNO: Message Content Intent está desligado, então não dá para ler o texto das fichas nem o histórico. "
                "NÃO invente detalhes de fichas. Só mencione isso se perguntarem especificamente sobre uma ficha."
            )
        if self.player_lore_summary:
            parts.append(
                "=== REFERÊNCIA DE FUNDO: FICHAS E SKILLS (use SÓ se tiver a ver com a mensagem atual) ===\n"
                + self.player_lore_summary
            )
        if self.geral_memory_summary and not in_geral:
            parts.append(
                "=== REFERÊNCIA DE FUNDO: CONVERSAS DO #GERAL (use SÓ se fizer sentido, sem forçar) ===\n"
                + self.geral_memory_summary
            )
        parts.append(
            "=== REFERÊNCIA DE FUNDO: REGRAS DO RPG (use SÓ se for dúvida de regra/build) ===\n"
            + rule_context
        )
        if recent_names:
            parts.append(f"Pessoas falando recentemente aqui: {', '.join(recent_names)}")
        if recent_lines:
            parts.append("=== CONVERSA RECENTE AQUI ===\n" + "\n".join(recent_lines[-10:]))
        if self.recent_bot_replies:
            parts.append(
                "=== SUAS ÚLTIMAS RESPOSTAS (PROIBIDO repetir a mesma piada, frase ou assunto) ===\n"
                + "\n".join(f"- {r}" for r in self.recent_bot_replies[-4:])
            )
        parts.append(f"Responda naturalmente à mensagem de {author_name}: {question}")
        prompt = "\n\n".join(parts)
        last_exc = None
        for model_name in AI_MODEL_CHAIN:
            try:
                interaction = self.genai_client.interactions.create(
                    model=model_name,
                    input=prompt,
                    system_instruction=AI_SYSTEM_INSTRUCTION,
                    generation_config={"max_output_tokens": AI_MAX_OUTPUT_TOKENS},
                    store=False,
                )
                self.last_ai_model = model_name
                self.last_ai_error = ""
                reply = (interaction.output_text or "").strip()
                if reply:
                    self.recent_bot_replies.append(reply[:180])
                    self.recent_bot_replies = self.recent_bot_replies[-4:]
                return reply
            except Exception as exc:
                last_exc = exc
                err = str(exc).lower()
                if any(tok in err for tok in ("429", "too_many_requests", "rate limit", "quota", "resource_exhausted", "404", "not found")):
                    log.warning("SUPORTE-IA: modelo %s indisponível/sem cota; tentando próximo fallback.", model_name)
                    continue
                raise
        raise last_exc

    async def handle_ai_mention(self, message):
        if GEMINI_SUPPORT_CHANNELS and message.channel.id not in GEMINI_SUPPORT_CHANNELS:
            return
        perms = message.channel.permissions_for(message.guild.me) if message.guild.me else None
        if not perms or not (perms.view_channel and perms.send_messages):
            return
        question = re.sub(rf"<@!?{self.user.id}>", "", message.content or "").strip()
        question = re.sub(rf"<@!?{SAMARA_USER_ID}>", "Samara (Xaxazinha / Nanachi)", question)
        author_label = (
            f"{message.author.display_name} (Samara / Xaxazinha / Nanachi, ID {SAMARA_USER_ID})"
            if message.author.id == SAMARA_USER_ID
            else message.author.display_name
        )
        if not question:
            await message.reply(
                "Fala! Manda a dúvida ou a resenha junto com a marcação que eu respondo 👀",
                allowed_mentions=USER_MENTIONS,
            )
            return
        if self.genai_client is None:
            log.warning("SUPORTE-IA: GEMINI_API_KEY ou google-genai indisponível.")
            await message.reply(
                "Tô sem a chave do Gemini ainda! Usa `/ativar_ia` ou o botão lá no controle-bot pra me ligar.",
                allowed_mentions=USER_MENTIONS,
            )
            return
        now = time.monotonic()
        last = self.ai_cooldowns.get(message.author.id, -1e9)
        wait = int(AI_COOLDOWN_SECONDS - (now - last))
        if wait > 0:
            await message.reply(
                f"Calma aí, respira {wait}s antes de mandar outra 😅",
                allowed_mentions=USER_MENTIONS,
            )
            return
        self.ai_cooldowns[message.author.id] = now
        if (now - self.player_lore_updated_at) >= AI_LORE_REFRESH_SECONDS:
            await self.load_player_lore()
        recent_names, recent_lines = await self.collect_recent_chat(message.channel)
        try:
            async with message.channel.typing():
                answer = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.ask_gemini,
                        question,
                        author_label,
                        recent_names,
                        recent_lines,
                        message.channel.id == GENERAL_CHANNEL_ID,
                    ),
                    timeout=30,
                )
            if not answer:
                answer = "Deu branco aqui, manda de novo ou chama o Mestre 😅"
            if len(answer) > 1900:
                answer = answer[:1897].rstrip() + "..."
            await message.reply(answer, allowed_mentions=USER_MENTIONS)
            log.info("SUPORTE-IA: resposta enviada para %s (%s) no canal %s.",
                     message.author.name, message.author.id, message.channel.id)
        except Exception as exc:
            self.last_ai_error = f"{type(exc).__name__}: {str(exc)[:180]}"
            err = str(exc).lower()
            if any(tok in err for tok in ("429", "too_many_requests", "rate limit", "quota", "resource_exhausted")):
                log.warning("SUPORTE-IA: limite de cota atingido em todos os modelos: %s", exc)
                await message.reply(
                    "Bati o limite gratuito de todos os modelos por agora — tenta daqui a pouco ou chama o Mestre!",
                    allowed_mentions=USER_MENTIONS,
                )
            else:
                log.exception("SUPORTE-IA: erro ao consultar Gemini.")
                await message.reply(
                    "Deu ruim aqui na conexão da Torre T, tenta de novo já já!",
                    allowed_mentions=USER_MENTIONS,
                )

    def check_party_answer(self, message):
        session = self.active_parties.get(message.channel.id)
        if not session or not session.get("accepting"):
            return False
        raw = message.content or ""
        if self.user is not None:
            raw = re.sub(rf"<@!?{self.user.id}>", "", raw).strip()
        if not raw:
            return False
        current = session.get("current_question")
        if not current:
            return False
        if match_party_answer(raw, current["answers"]):
            session["accepting"] = False
            session["winner"] = message.author
            session["event"].set()
            return True
        return False

    def generate_sheet_party_questions(self, count):
        if self.genai_client is None or not self.player_lore_summary or not self.intents.message_content:
            return []
        prompt = (
            f"Com base APENAS nas fichas e skills reais abaixo do nosso RPG, crie {count} perguntas curtas e divertidas de quiz "
            "(sobre raça, classe, nome do personagem, poder ou skill de algum jogador específico).\n"
            "Responda APENAS com um JSON válido no formato de lista:\n"
            '[{"q": "Pergunta aqui?", "answers": ["resposta curta 1", "variacao 2"], "display": "Resposta Bonita", "category": "Fichas & Skills"}]\n'
            "Regras: respostas curtas (1 a 3 palavras) fáceis de digitar no chat, sem inventar nada fora do texto abaixo.\n\n"
            f"{self.player_lore_summary[:6000]}"
        )
        for model_name in AI_MODEL_CHAIN:
            try:
                interaction = self.genai_client.interactions.create(
                    model=model_name,
                    input=prompt,
                    generation_config={"max_output_tokens": 700},
                    store=False,
                )
                raw = (interaction.output_text or "").strip()
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S).strip()
                start = raw.find("[")
                end = raw.rfind("]")
                if start != -1 and end != -1:
                    raw = raw[start:end + 1]
                items = json.loads(raw)
                parsed = []
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    q = str(item.get("q", "")).strip()
                    display = str(item.get("display", "")).strip()
                    answers = [str(a).strip() for a in item.get("answers", []) if str(a).strip()]
                    if q and display and answers:
                        parsed.append({
                            "category": str(item.get("category", "Fichas & Skills")).strip() or "Fichas & Skills",
                            "q": q,
                            "answers": tuple(answers),
                            "display": display,
                        })
                if parsed:
                    return parsed[:count]
            except Exception as exc:
                log.warning("PARTY: falha ao gerar perguntas das fichas com %s: %s", model_name, exc)
        return []

    async def run_party_game(self, channel, starter_id, rounds, tema):
        session = {
            "starter_id": starter_id,
            "cancelled": False,
            "accepting": False,
            "current_question": None,
            "winner": None,
            "event": asyncio.Event(),
            "scores": {},
            "names": {},
        }
        self.active_parties[channel.id] = session
        try:
            if tema in ("misto", "rpg"):
                if (time.monotonic() - self.player_lore_updated_at) >= AI_LORE_REFRESH_SECONDS or not self.player_lore_summary:
                    await self.load_player_lore()
            pool = []
            sheet_target = max(2, rounds // 2) if tema == "rpg" else (max(2, rounds // 3) if tema == "misto" else 0)
            if sheet_target > 0:
                ai_qs = await asyncio.to_thread(self.generate_sheet_party_questions, sheet_target)
                pool.extend(ai_qs)
            rpg_list = list(PARTY_RPG_QUESTIONS)
            dc_list = list(PARTY_DC_QUESTIONS)
            secrets.SystemRandom().shuffle(rpg_list)
            secrets.SystemRandom().shuffle(dc_list)
            if tema == "dc":
                pool.extend(dc_list)
            elif tema == "rpg":
                pool.extend(rpg_list)
            else:
                interleaved = []
                for i in range(max(len(rpg_list), len(dc_list))):
                    if i < len(dc_list):
                        interleaved.append(dc_list[i])
                    if i < len(rpg_list):
                        interleaved.append(rpg_list[i])
                pool.extend(interleaved)
            questions = pool[:rounds]
            secrets.SystemRandom().shuffle(questions)
            if not questions:
                await channel.send("Não consegui montar perguntas pro Party Mode agora 😅", allowed_mentions=MENTIONS)
                return

            intent_note = (
                ""
                if self.intents.message_content
                else f"\n⚠️ *Aviso: como o Message Content Intent está desligado, marque {self.user.mention} junto com sua resposta!*"
            )
            intro = discord.Embed(
                title="🎉 PARTY MODE — QUIZ DA TORRE T",
                description=(
                    f"Serão **{len(questions)} rodadas** ({PARTY_ROUND_SECONDS}s por pergunta)!\n"
                    "Mandem a resposta direto no chat — quem acertar primeiro leva o ponto! ⚡\n"
                    f"*(Use `/party_parar` se quiser encerrar antes.)*{intent_note}"
                ),
                colour=0xFFB800,
            )
            await channel.send(embed=intro, allowed_mentions=MENTIONS)
            await asyncio.sleep(3)

            for idx, q in enumerate(questions, start=1):
                if session["cancelled"] or self.is_closed():
                    break
                session["current_question"] = q
                session["winner"] = None
                session["event"] = asyncio.Event()
                embed = discord.Embed(
                    title=f"❓ Rodada {idx}/{len(questions)} — {q['category']}",
                    description=f"**{q['q']}**\n\n⏳ *{PARTY_ROUND_SECONDS} segundos para responder no chat!*",
                    colour=0x00A9DB,
                )
                await channel.send(embed=embed, allowed_mentions=MENTIONS)
                session["accepting"] = True
                try:
                    await asyncio.wait_for(session["event"].wait(), timeout=PARTY_ROUND_SECONDS)
                except asyncio.TimeoutError:
                    pass
                session["accepting"] = False
                if session["cancelled"]:
                    break
                winner = session["winner"]
                if winner is not None:
                    session["scores"][winner.id] = session["scores"].get(winner.id, 0) + 1
                    session["names"][winner.id] = winner.display_name
                    pts = session["scores"][winner.id]
                    await channel.send(
                        f"🎯 **{winner.mention} acertou!** Resposta: **{q['display']}** — agora com **{pts} ponto(s)**!",
                        allowed_mentions=USER_MENTIONS,
                    )
                else:
                    await channel.send(
                        f"⏰ Tempo esgotado! A resposta era **{q['display']}**. Ninguém levou essa 😅",
                        allowed_mentions=MENTIONS,
                    )
                if idx < len(questions) and not session["cancelled"]:
                    await asyncio.sleep(3)

            if session["scores"]:
                ranking = sorted(session["scores"].items(), key=lambda kv: kv[1], reverse=True)
                medals = ("🥇", "🥈", "🥉")
                lines = []
                for pos, (uid, pts) in enumerate(ranking[:10]):
                    badge = medals[pos] if pos < len(medals) else f"{pos + 1}º"
                    lines.append(f"{badge} **{session['names'].get(uid, uid)}** — {pts} ponto(s)")
                title = "🏆 FIM DO PARTY MODE — PLACAR FINAL" if not session["cancelled"] else "🛑 PARTY MODE ENCERRADO — PLACAR"
                board = discord.Embed(title=title, description="\n".join(lines), colour=0x57F287)
                await channel.send(embed=board, allowed_mentions=MENTIONS)
            else:
                msg = "🛑 Party Mode encerrado sem pontos." if session["cancelled"] else "🏆 Fim do Party Mode! Ninguém pontuou dessa vez — bora estudar o RPG 😂"
                await channel.send(msg, allowed_mentions=MENTIONS)
        except Exception:
            log.exception("PARTY: erro durante a partida no canal %s.", channel.id)
            try:
                await channel.send("Deu um curto-circuito no Party Mode, tenta iniciar de novo!", allowed_mentions=MENTIONS)
            except discord.HTTPException:
                pass
        finally:
            self.active_parties.pop(channel.id, None)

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
async def canais(interaction: discord.Interaction):
    if not is_authorized(interaction):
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
@app_commands.describe(mensagem="Texto que o bot vai enviar", canal="Canal de destino (padrão: geral)")
async def falar(interaction: discord.Interaction, mensagem: str, canal: discord.TextChannel | None = None):
    client = interaction.client
    if not is_authorized(interaction):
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
async def painel(interaction: discord.Interaction):
    if not is_authorized(interaction):
        return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
    await interaction.response.send_message(
        f"Clique no botão abaixo para mandar mensagem em tempo real em <#{GENERAL_CHANNEL_ID}> ou ativar a IA:",
        view=ControlPanelView(),
        ephemeral=True,
    )


@bot.tree.command(name="ativar_ia", description="Ativa o suporte de IA colando a GEMINI_API_KEY de forma privada (em memória)")
@app_commands.guild_only()
async def ativar_ia(interaction: discord.Interaction):
    if not is_authorized(interaction):
        return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
    await interaction.response.send_modal(SetGeminiKeyModal())


@bot.tree.command(name="status_ia", description="Mostra status da IA, intents e quantas fichas/mensagens ela leu")
@app_commands.guild_only()
async def status_ia(interaction: discord.Interaction):
    client = interaction.client
    if not is_authorized(interaction):
        return await interaction.response.send_message("Apenas mestres autorizados.", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    await client.load_player_lore()
    s = client.lore_stats
    mc = "✅ ATIVADA" if client.intents.message_content else "❌ DESATIVADA (o Discord oculta textos de fichas/skills/geral!)"
    ia = f"✅ Ativa (`{client.last_ai_model}`)" if client.genai_client else "❌ Sem chave (use `/ativar_ia`)"
    err_line = f"\n- **Último erro:** `{client.last_ai_error}`" if client.last_ai_error else ""
    await interaction.followup.send(
        f"**Status da IA da Torre T**\n"
        f"- **Gemini:** {ia}\n"
        f"- **Fallback:** `{', '.join(AI_MODEL_CHAIN)}`\n"
        f"- **Message Content Intent:** {mc}\n"
        f"- **Fichas lidas (`#enviar-ficha`):** {s['sheets']} autor(es)\n"
        f"- **Skills lidas (`#enviar-skills`):** {s['skills']} autor(es)\n"
        f"- **Mensagens lidas no `#geral`:** {s['geral']} mensagem(ns)\n"
        f"- **Textos legíveis no total:** {s['readable']}{err_line}",
        ephemeral=True,
    )


@bot.tree.command(name="party", description="Inicia um quiz interativo no chat sobre o RPG, fichas, skills, DC e Jovens Titãs!")
@app_commands.guild_only()
@app_commands.describe(rodadas="Quantidade de perguntas (3 a 15, padrão: 6)", tema="Tema das perguntas")
@app_commands.choices(tema=[
    app_commands.Choice(name="Misto (RPG + Fichas + DC/Titãs)", value="misto"),
    app_commands.Choice(name="Só RPG, Fichas e Skills", value="rpg"),
    app_commands.Choice(name="Só DC, Jovens Titãs e Liga da Justiça", value="dc"),
])
async def party(interaction: discord.Interaction, rodadas: app_commands.Range[int, 3, 15] = 6, tema: str = "misto"):
    client = interaction.client
    if interaction.guild_id != client.target:
        return await interaction.response.send_message("Servidor não autorizado.", ephemeral=True)
    if not isinstance(interaction.channel, discord.TextChannel):
        return await interaction.response.send_message("Use o `/party` em um canal de texto.", ephemeral=True)
    if interaction.channel.id in client.active_parties:
        return await interaction.response.send_message("Já tem um Party Mode rolando neste canal! Use `/party_parar` pra encerrar.", ephemeral=True)
    await interaction.response.send_message("🎉 Preparando o **Party Mode**... segura que vai começar!", ephemeral=True)
    asyncio.create_task(client.run_party_game(interaction.channel, interaction.user.id, rodadas, tema))


@bot.tree.command(name="party_parar", description="Encerra o Party Mode em andamento neste canal")
@app_commands.guild_only()
async def party_parar(interaction: discord.Interaction):
    client = interaction.client
    if interaction.guild_id != client.target or not interaction.channel:
        return await interaction.response.send_message("Servidor não autorizado.", ephemeral=True)
    session = client.active_parties.get(interaction.channel.id)
    if not session:
        return await interaction.response.send_message("Não tem nenhum Party Mode rolando neste canal.", ephemeral=True)
    if interaction.user.id != session["starter_id"] and not is_authorized(interaction):
        return await interaction.response.send_message("Apenas quem iniciou o Party Mode ou um mestre pode parar.", ephemeral=True)
    session["cancelled"] = True
    session["accepting"] = False
    session["event"].set()
    await interaction.response.send_message("🛑 Encerrando o Party Mode...", ephemeral=True)


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Configure DISCORD_TOKEN como variável privada antes de iniciar.")
    commands = bot.tree.get_commands()
    for members_flag, content_flag in ((True, True), (False, True), (False, False)):
        try:
            bot.run(token, log_handler=None)
            break
        except discord.PrivilegedIntentsRequired:
            if (members_flag, content_flag) == (False, False):
                raise
            next_members, next_content = (False, True) if members_flag else (False, False)
            log.warning(
                "Discord negou intents privilegiadas (members=%s, message_content=%s); tentando (members=%s, message_content=%s).",
                members_flag, content_flag, next_members, next_content,
            )
            bot = Titans(enable_members=next_members, enable_message_content=next_content)
            for command in commands:
                bot.tree.add_command(command)
