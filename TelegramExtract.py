"""
TelegramExtract - Bot Python para extrair/adicionar membros em grupos do Telegram.

Correções aplicadas:
- Leitura/escrita segura do TelegramExtract.json.
- JSON salvo com indentação e UTF-8.
- Tratamento melhor para FloodWait, PeerFlood, privacidade e usuários sem username/nome.
- Correção de mensagens e nomes de chaves com fallback para compatibilidade.
- Validações simples de configuração antes de iniciar.

Use apenas em grupos/contas onde você tenha permissão e respeite as regras do Telegram.
"""

import json
import random
import re
import sys
import time
from pathlib import Path

from colorama import Fore, init
from telethon import errors, functions, types
from telethon.sync import TelegramClient

init(autoreset=True, convert=True)

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "TelegramExtract.json"
TOTAL_DE_MEMBROS_ADICIONADO = 0


class TelegramExtract:
    @staticmethod
    def configuracoes(newConfiguracoes=None):
        """Retorna ou atualiza as configurações do arquivo TelegramExtract.json."""
        mensagem_arquivo_nao_encontrado = (
            f'{Fore.RED}[ARQUIVO NÃO ENCONTRADO]{Fore.RESET} '
            'Arquivo dependente "TelegramExtract.json" não encontrado. '
            'Baixe novamente o projeto ou crie o arquivo de configuração.'
        )

        try:
            if newConfiguracoes is not None:
                with CONFIG_FILE.open("w", encoding="utf-8") as f:
                    json.dump(newConfiguracoes, f, indent=4, ensure_ascii=False)

            with CONFIG_FILE.open("r", encoding="utf-8") as f:
                return json.load(f)

        except FileNotFoundError:
            print(mensagem_arquivo_nao_encontrado)
            TelegramExtract.exit()
        except json.JSONDecodeError as erro:
            print(f'{Fore.RED}[JSON INVÁLIDO]{Fore.RESET} Erro no TelegramExtract.json: {erro}')
            TelegramExtract.exit()
        except Exception as erro:
            print(f'{Fore.RED}[ERRO]{Fore.RESET} Não foi possível ler/salvar as configurações: {erro}')
            return False

    @staticmethod
    def obter_config_anti_spam(config, chave, padrao):
        """Lê configurações antigas mantendo compatibilidade com o JSON atual."""
        return config.get("Sistema Anti-Spam", {}).get(chave, padrao)

    @staticmethod
    def conectar_em_conta_do_telegram(phone, api_id, api_hash):
        """Conecta em uma conta do Telegram usando phone, api_id e api_hash."""
        mensagem_conectada = f'{Fore.GREEN}[CONTA DO TELEGRAM]{Fore.RESET} Telegram({phone}) conectado'
        mensagem_sendcode = f'{Fore.GREEN}[CONTA DO TELEGRAM]{Fore.RESET} Digite seu código de confirmação ({phone}):'
        mensagem_flood = f'{Fore.RED}[CONTA DO TELEGRAM]{Fore.RESET} FloodError detectado na conta ({phone}). Aguarde </NUMBERS> segundos.'
        mensagem_banida = f'{Fore.RED}[CONTA DO TELEGRAM]{Fore.RESET} Conta do Telegram ({phone}) banida'
        mensagem_erro = f'{Fore.RED}[CONTA DO TELEGRAM]{Fore.RESET} Não foi possível conectar na conta ({phone})'

        try:
            client = TelegramClient(str(phone), int(api_id), str(api_hash))
            client.connect()

            if not client.is_user_authorized():
                try:
                    client.send_code_request(phone)
                    print(mensagem_sendcode, end=" ")
                    client.sign_in(phone, input().strip())
                except errors.FloodError as erro:
                    segundos = getattr(erro, "seconds", None) or TelegramExtract.extrair_segundos_do_erro(erro)
                    print(mensagem_flood.replace("</NUMBERS>", str(segundos)))
                    return False, None
                except errors.PhoneNumberBannedError:
                    print(mensagem_banida)
                    return False, None
                except Exception as erro:
                    print(f'{mensagem_erro}: {erro}')
                    return False, None

            if client.is_connected():
                print(mensagem_conectada)
                return True, client

            print(mensagem_erro)
            return False, None

        except errors.FloodError as erro:
            segundos = getattr(erro, "seconds", None) or TelegramExtract.extrair_segundos_do_erro(erro)
            print(mensagem_flood.replace("</NUMBERS>", str(segundos)))
            return False, None
        except Exception as erro:
            print(f'{mensagem_erro}: {erro}')
            return False, None

    @staticmethod
    def extrair_segundos_do_erro(erro):
        """Extrai segundos de uma exceção quando Telethon não fornece erro.seconds."""
        texto = " ".join(str(arg) for arg in getattr(erro, "args", [])) or str(erro)
        numeros = re.findall(r"\d+", texto)
        return int(numeros[0]) if numeros else 60

    @staticmethod
    def esperar_intervalo(intervalo, padrao=(60, 180)):
        """Aguarda um intervalo aleatório seguro."""
        try:
            minimo, maximo = int(intervalo[0]), int(intervalo[1])
            if minimo > maximo:
                minimo, maximo = maximo, minimo
            time.sleep(random.randint(minimo, maximo))
        except Exception:
            time.sleep(random.randint(*padrao))

    @staticmethod
    def remover_membro_filtrado(config, usuario):
        """Remove usuário da fila de membros filtrados e salva o JSON."""
        try:
            if usuario in config.get("Membros Filtrados", []):
                config["Membros Filtrados"].remove(usuario)
                TelegramExtract.configuracoes(newConfiguracoes=config)
        except Exception as erro:
            print(f'{Fore.RED}[ERRO]{Fore.RESET} Não foi possível atualizar a lista de membros: {erro}')

    @staticmethod
    def adicionar_membros(client, grupo, account):
        """Adiciona membros filtrados ao grupo escolhido."""
        global TOTAL_DE_MEMBROS_ADICIONADO

        config = TelegramExtract.configuracoes()
        anti_spam = config.get("Sistema Anti-Spam", {})
        limite_por_conta = int(anti_spam.get("limide de adicao de membros por conta", 20))
        intervalo_adicao = anti_spam.get("aguardar(segundos) a cada adicao de membro", [60, 180])
        intervalo_peerflood = anti_spam.get("aguardar(segundos) por peerflooderror", [100, 1000])

        membros = config.get("Membros Filtrados", [])[:limite_por_conta]

        for usuario in membros:
            username = usuario.get("username")
            if not username:
                TelegramExtract.remover_membro_filtrado(config, usuario)
                continue

            try:
                usuario_entity = client.get_input_entity(username)
                client(functions.channels.InviteToChannelRequest(grupo, [usuario_entity]))
                TOTAL_DE_MEMBROS_ADICIONADO += 1
                TelegramExtract.remover_membro_filtrado(config, usuario)
                config = TelegramExtract.configuracoes()

                total_msg = (
                    "Apenas 1 membro foi adicionado"
                    if TOTAL_DE_MEMBROS_ADICIONADO == 1
                    else f"{TOTAL_DE_MEMBROS_ADICIONADO} membros foram adicionados"
                )
                print(
                    f'{Fore.GREEN}{account.replace(".session", "")}{Fore.RESET} adicionou '
                    f'{Fore.GREEN}@{username}{Fore.RESET} no grupo | {Fore.LIGHTBLACK_EX}{total_msg}'
                )
                TelegramExtract.esperar_intervalo(intervalo_adicao)

            except errors.FloodWaitError as erro:
                segundos = getattr(erro, "seconds", None) or TelegramExtract.extrair_segundos_do_erro(erro)
                print(f'{Fore.RED}[CONTA {account.replace(".session", "")}] FloodWaitError. Aguardando {segundos} segundos.')
                time.sleep(int(segundos))
            except errors.PeerFloodError:
                try:
                    segundos = random.randint(int(intervalo_peerflood[0]), int(intervalo_peerflood[1]))
                except Exception:
                    segundos = random.randint(100, 1000)
                print(f'{Fore.RED}[CONTA {account.replace(".session", "")}] PeerFloodError. Aguardando {segundos} segundos.')
                time.sleep(segundos)
            except errors.UserPrivacyRestrictedError:
                TelegramExtract.remover_membro_filtrado(config, usuario)
                print(
                    f'{Fore.RED}[CONTA {account.replace(".session", "")}] '
                    f'O usuário @{username} não permite ser adicionado por privacidade.'
                )
                TelegramExtract.esperar_intervalo(intervalo_adicao)
            except Exception as erro:
                TelegramExtract.remover_membro_filtrado(config, usuario)
                print(f'{Fore.RED}[CONTA {account.replace(".session", "")}] Erro ao adicionar @{username}: {erro}')
                TelegramExtract.esperar_intervalo(intervalo_adicao)

    @staticmethod
    def exit():
        """Fecha o programa."""
        input("Pressione ENTER para sair...")
        sys.exit()


def escolher_grupo(client, mensagem):
    """Lista grupos/canais e retorna o grupo escolhido."""
    while True:
        try:
            grupos = []
            print(mensagem)
            for dialog in client.get_dialogs():
                if dialog.is_group and dialog.is_channel:
                    grupos.append(dialog)
                    indice = len(grupos)
                    participantes = getattr(dialog.entity, "participants_count", "?")
                    admin = getattr(dialog.entity, "admin_rights", None) is not None
                    admin_txt = f", {Fore.GREEN}admin{Fore.LIGHTBLACK_EX}" if admin else ""
                    print(f'   {indice}. {dialog.name} {dialog.id}{Fore.LIGHTBLACK_EX}({participantes} participantes{admin_txt}){Fore.RESET}')

            if not grupos:
                print(f'{Fore.RED}[GRUPOS]{Fore.RESET} Nenhum grupo/canal encontrado nessa conta.')
                return None

            escolha = int(input('   digite sua escolha: ').strip())
            if 1 <= escolha <= len(grupos):
                return grupos[escolha - 1]
            raise ValueError("Escolha fora da lista")
        except Exception:
            print(f'{Fore.RED}[GRUPO INVÁLIDO]{Fore.RESET} Escolha inválida. Tente novamente.')


def extrair_membros(client, grupo):
    """Extrai membros por busca alfabética e retorna lista de membros filtrados."""
    print('\n\n   Grupo escolhido: {}{}'.format(Fore.GREEN, grupo.name))
    alfabeto = list("abcdefghijklmnopqrstuvwxyz")
    membros_filtrados = []
    ids_vistos = set()

    for key in alfabeto:
        offset = 0
        limit = 100
        while True:
            participantes = client(functions.channels.GetParticipantsRequest(
                grupo,
                types.ChannelParticipantsSearch(key),
                offset,
                limit,
                hash=0,
            ))

            if not participantes.users:
                print(f'      Usuários filtrados por Search({key}): {offset}')
                break

            for user in participantes.users:
                try:
                    first_name = user.first_name or ""
                    username = user.username

                    if not first_name or not username or user.id in ids_vistos:
                        continue

                    if re.findall(r"\b[a-zA-Z]", first_name)[0].lower() == key:
                        membros_filtrados.append({
                            "username": username,
                            "id": user.id,
                            "access_hash": user.access_hash,
                        })
                        ids_vistos.add(user.id)
                except Exception:
                    continue

            offset += len(participantes.users)

    print(f'         {Fore.GREEN}{len(membros_filtrados)} membros filtrados do grupo {grupo.name}')
    return membros_filtrados


def main():
    mensagem_nenhuma_conta = f'{Fore.RED}[CONTAS DO TELEGRAM]{Fore.RESET} Nenhuma conta do Telegram encontrada. Configure TelegramExtract.json.'

    config = TelegramExtract.configuracoes()
    contas = config.get("Telegram Accounts", {})

    if not contas:
        print(mensagem_nenhuma_conta)
        TelegramExtract.exit()

    try:
        while True:
            for account in contas:
                config = TelegramExtract.configuracoes()
                conta = config["Telegram Accounts"][account]
                phone = conta.get("phone")
                api_id = conta.get("api_id")
                api_hash = conta.get("api_hash")

                if not phone or not api_id or not api_hash:
                    print(f'{Fore.RED}[CONFIG]{Fore.RESET} Conta {account} está incompleta no JSON.')
                    continue

                status, client = TelegramExtract.conectar_em_conta_do_telegram(phone, api_id, api_hash)
                if not status:
                    continue

                if len(config.get("Membros Filtrados", [])) == 0:
                    grupo_extracao = escolher_grupo(
                        client,
                        f'{Fore.GREEN}[CONTA DO TELEGRAM {phone}]{Fore.RESET} escolha um grupo para extrair membros',
                    )
                    if grupo_extracao is None:
                        continue

                    config["Membros Filtrados"] = extrair_membros(client, grupo_extracao)
                    config = TelegramExtract.configuracoes(newConfiguracoes=config)

                config = TelegramExtract.configuracoes()
                print(f'{Fore.GREEN}[MEMBROS]{Fore.RESET} {len(config.get("Membros Filtrados", []))} membros filtrados prontos para serem adicionados ao grupo')

                grupo_destino = escolher_grupo(
                    client,
                    f'{Fore.GREEN}[CONTA DO TELEGRAM {phone}]{Fore.RESET} escolha um grupo para adicionar membros',
                )
                if grupo_destino is None:
                    continue

                config["grupo.id"] = str(grupo_destino.id)
                config = TelegramExtract.configuracoes(newConfiguracoes=config)
                print(f'   grupo escolhido: {Fore.GREEN}{grupo_destino.name}')

                TelegramExtract.adicionar_membros(client, grupo_destino, account)

            config = TelegramExtract.configuracoes()
            anti_spam = config.get("Sistema Anti-Spam", {})
            hibernacao = int(anti_spam.get("periodo de horas(em segundos) que contas ira hibernar após atingir limites de adicao de membros", 28800))
            limite = int(anti_spam.get("limide de adicao de membros por conta", 20))
            print(f'{Fore.GREEN}[SISTEMA ANTI-SPAM]{Fore.RESET} Limite atingido. Aguardando {hibernacao} segundos para adicionar {limite} membros por conta novamente.')
            time.sleep(hibernacao)

    except KeyboardInterrupt:
        print(f'\n{Fore.YELLOW}[SAINDO]{Fore.RESET} Execução interrompida pelo usuário.')
    except Exception as erro:
        print(f'{Fore.RED}[*] Error: {erro}')
        TelegramExtract.exit()


if __name__ == "__main__":
    main()
