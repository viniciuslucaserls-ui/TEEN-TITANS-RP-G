# TEEN TITANS RP/G

Bot exclusivo de sistema: regras, raças, classes, atributos, combate, afeição, poderes e dados. Não narra, não interpreta personagens e não gera regras com IA.

## Executar

Python 3.11+; `pip install -r requirements.txt`; configure as variáveis de ambiente e execute `python bot.py`. No Railway, use `python bot.py` como start command. Nunca publique tokens no GitHub. Configure `DISCORD_TOKEN` nas variáveis privadas da hospedagem. `DISCORD_GUILD_ID` restringe ao servidor escolhido; se não definido, o bot só seleciona um servidor quando pertence a exatamente um. `DISCORD_CHANNEL_IDS` contém os IDs de canais de publicação aprovados, separados por vírgulas. Por padrão nenhum canal pode receber publicação automática.

## Comandos

- `/rolar dados:2d20+3` — rolagens de dados.
- `/canais` — lista privada de canais visíveis ao bot e ao mestre; exige Gerenciar Servidor.

## Publicações

`publicacoes.json` inicia vazio. Somente adicionar regras previamente aprovadas pelo mestre. Cada item contém `id` (identificador estável), `channel_id` (string com ID de canal autorizado), `title` (até 256 caracteres), `body` (até 4096 caracteres). O bot sincroniza ao iniciar; procura uma mensagem de sua própria autoria com o identificador no rodapé e atualiza a existente ou cria uma nova. Não apaga mensagens. Remover um item do arquivo não apaga sua publicação. Não modificar o ID ou mover uma publicação de canal sem revisão, pois isso pode criar uma nova mensagem. Use uma única réplica do bot. Permissões: visualizar canal, enviar mensagens, incorporar links, ler histórico. Não é necessário acesso de administrador ou conteúdo privilegiado de mensagens.

Mantenha o repositório privado e restrinja permissões de edição e deploy a administradores confiáveis. As regras, uma vez colocadas no repositório público, também ficam públicas. Nenhuma regra é publicada nesta versão inicial até configurar os canais e aprovar os textos.

## Estado

Versão inicial do código; ainda requer teste real no Discord e configuração da hospedagem. Sem API de IA.
