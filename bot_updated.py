import discord
from discord.ext import commands
from discord.ui import Modal, TextInput, View, Button
import aiohttp
from datetime import datetime
from typing import Optional
import string
import random
import firebase_admin
from firebase_admin import credentials, db

# ==================== КОНФИГУРАЦИЯ ====================

TOKEN = "MTQ1MTA4NzUzODIxODU5ODQxMA.G9xdIL.a5KTMdnwVbmRrxMEokVJyLKyMJIjt_PykHZcJ8"
GUILD_ID = 1374453627074383882
APPLICATION_CHANNEL_ID = 1374702875707441193
REVIEW_CHANNEL_ID = 1451082781047263294
PROMOTION_CHANNEL_ID = 1374788684049547357
TRAINEE_ROLE_ID = 1374459725617299559
FIRED_ROLE_ID = 1374721803137847416
TEST_ROLE_ID = 1451148461134319636
USER_ID_FOR_RESULTS = 990648007135473744  # ID пользователя для отправки результатов

WEBHOOK_URL = "https://discord.com/api/webhooks/1451091063476584527/xbJBbQpdIv53eC7vactEg7ABlvvFGzi_WJzqdl8YXMhz0S6GjdE-tyTFbO55TxAJilaQ"
FIREBASE_DB_URL = "https://kdev-579e1-default-rtdb.europe-west1.firebasedatabase.app"

# Словари
applications_data: dict[int, dict] = {}
test_codes: dict[str, dict] = {}

# Интенты
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ==================== FIREBASE ИНИЦИАЛИЗАЦИЯ ====================

FIREBASE_ENABLED = False

try:
    # Пытаемся загрузить Firebase
    cred = credentials.Certificate("serviceAccountKey.json")
    firebase_admin.initialize_app(cred, {
        'databaseURL': FIREBASE_DB_URL
    })
    FIREBASE_ENABLED = True
    print("✅ Firebase подключён успешно")
except FileNotFoundError:
    print("⚠️  serviceAccountKey.json не найден. Коды будут только в памяти.")
except Exception as e:
    print(f"⚠️  Ошибка Firebase: {e}")

# ==================== ПАНЕЛЬ ЗАЯВОК ====================

class ApplicationPanelView(View):
    """Главная панель для подачи заявки"""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Подать заявку", style=discord.ButtonStyle.primary, custom_id="apply_button")
    async def apply_button(self, interaction: discord.Interaction, button: Button):
        await interaction.response.send_modal(ApplicationModal())


# ==================== МОДАЛЬНЫЕ ОКНА ====================

class ApplicationModal(Modal, title="Форма заявки в ОСБ"):
    """Модальное окно для подачи заявки"""
    
    roblox_nick = TextInput(
        label="Ник Roblox",
        placeholder="Введите ваш ник Roblox",
        max_length=32
    )
    
    discord_nick = TextInput(
        label="Ник Discord",
        placeholder="Введите ваш ник Discord",
        max_length=32
    )
    
    shooting_experience = TextInput(
        label="Имеется опыт в стрельбе? (Да/Нет)",
        placeholder="Да или Нет",
        max_length=3
    )
    
    responsibility = TextInput(
        label="Вы понимаете ответственность за нарушения?",
        placeholder="Да или Нет",
        max_length=3
    )
    
    motivation = TextInput(
        label="Причина вступления + Почему вас?",
        placeholder="Напишите причину и почему вас принять",
        max_length=1000,
        style=discord.TextStyle.paragraph
    )

    async def on_submit(self, interaction: discord.Interaction):
        """Обработка отправки заявки"""
        user = interaction.user

        if interaction.guild is None:
            await interaction.response.send_message(
                "❌ Заявку можно отправить только на сервере.",
                ephemeral=True
            )
            return
        
        app_id = len(applications_data) + 1
        applications_data[app_id] = {
            "user_id": user.id,
            "user_name": str(user),
            "roblox_nick": self.roblox_nick.value,
            "discord_nick": self.discord_nick.value,
            "shooting_experience": self.shooting_experience.value,
            "responsibility": self.responsibility.value,
            "motivation": self.motivation.value,
            "user_avatar": user.avatar.url if user.avatar else user.default_avatar.url,
            "timestamp": datetime.now()
        }

        guild = bot.get_guild(GUILD_ID)
        if guild is None:
            await interaction.response.send_message(
                "❌ Гильдия не найдена (проверь GUILD_ID).",
                ephemeral=True
            )
            return

        review_channel = guild.get_channel(REVIEW_CHANNEL_ID)
        if not isinstance(review_channel, discord.TextChannel):
            await interaction.response.send_message(
                "❌ Канал рассмотрения заявок не найден или имеет неверный тип.",
                ephemeral=True
            )
            return
        
        embed = discord.Embed(
            title=f"Новая заявка #{app_id}",
            color=discord.Color.blue(),
            timestamp=datetime.now()
        )
        embed.set_thumbnail(url=applications_data[app_id]["user_avatar"])
        embed.add_field(name="Ник Roblox", value=self.roblox_nick.value, inline=False)
        embed.add_field(name="Ник Discord", value=f"{self.discord_nick.value} ({user.mention})", inline=False)
        embed.add_field(name="Опыт в стрельбе", value=self.shooting_experience.value, inline=True)
        embed.add_field(name="Ответственность", value=self.responsibility.value, inline=True)
        embed.add_field(name="Мотивация", value=self.motivation.value, inline=False)
        embed.set_footer(text=f"Заявитель: {user} | {datetime.now().strftime('%d.%m.%Y %H:%M')}")

        view = ReviewApplicationView(user.id, self.roblox_nick.value, self.discord_nick.value, app_id)
        
        message = await review_channel.send(embed=embed, view=view)
        applications_data[app_id]["message_id"] = message.id

        await interaction.response.send_message(
            "✅ Ваша заявка успешно отправлена на рассмотрение!\nОжидайте решения администрации.",
            ephemeral=True
        )


# ==================== VIEWS ====================

class ReviewApplicationView(View):
    """Кнопки для рассмотрения заявки"""
    def __init__(self, user_id: int, roblox_nick: str, discord_nick: str, app_id: int):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.roblox_nick = roblox_nick
        self.discord_nick = discord_nick
        self.app_id = app_id

    @discord.ui.button(label="Принять", style=discord.ButtonStyle.success)
    async def accept_button(self, interaction: discord.Interaction, button: Button):
        if not isinstance(interaction.user, discord.Member) or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ У вас нет прав!", ephemeral=True)
            return

        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("❌ Гильдия не найдена.", ephemeral=True)
            return

        user = guild.get_member(self.user_id)
        if user:
            try:
                role = guild.get_role(TRAINEE_ROLE_ID)
                if role:
                    await user.add_roles(role)

                dm_embed = discord.Embed(
                    color=discord.Color.green(),
                    description=(
                        f"✅ Здравствуйте, **{self.roblox_nick}**!\n\n"
                        f"Вы были **приняты на испытательный срок** в ОСБ \"Атлас\" "
                        f"**Командующим Составом**\n\n"
                        f"В данный момент вы находитесь в **академии**. "
                        f"Вся информация будет предоставлена позже!"
                    )
                )
                await user.send(embed=dm_embed)
            except Exception as e:
                print(f"Ошибка при выдаче роли/ЛС: {e}")

        await send_webhook_notification(
            f"ПРИНЯТИЕ: {self.roblox_nick}",
            applications_data[self.app_id]["user_avatar"],
            self.roblox_nick,
            self.discord_nick,
            self.user_id
        )

        button.disabled = True
        button.label = "Принято"
        for item in self.children:
            if isinstance(item, Button):
                item.disabled = True
        await interaction.response.edit_message(view=self)
        
        await interaction.followup.send("✅ Заявка принята и сохранена в логе!", ephemeral=True)

    @discord.ui.button(label="Отклонить", style=discord.ButtonStyle.danger)
    async def reject_button(self, interaction: discord.Interaction, button: Button):
        if not isinstance(interaction.user, discord.Member) or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ У вас нет прав!", ephemeral=True)
            return

        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("❌ Гильдия не найдена.", ephemeral=True)
            return

        user = guild.get_member(self.user_id)
        if user:
            try:
                dm_embed = discord.Embed(
                    color=discord.Color.red(),
                    description=(
                        f"❌ Здравствуйте, **{self.roblox_nick}**!\n\n"
                        f"К сожалению, ваша заявка в ОСБ \"Атлас\", "
                        f"рассмотренная **Командующим Составом**, была **отклонена**.\n\n"
                        f"Попробуйте позже!"
                    )
                )
                await user.send(embed=dm_embed)
            except Exception:
                pass

        button.disabled = True
        button.label = "Отклонено"
        for item in self.children:
            if isinstance(item, Button):
                item.disabled = True
        await interaction.response.edit_message(view=self)
        
        await interaction.followup.send("❌ Заявка отклонена!", ephemeral=True)


class EmployeeManagementView(View):
    """Кнопки управления сотрудником"""
    def __init__(self, user_id: int, roblox_nick: str, discord_nick: str, avatar_url: str):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.roblox_nick = roblox_nick
        self.discord_nick = discord_nick
        self.avatar_url = avatar_url

    @discord.ui.button(label="Повысить", style=discord.ButtonStyle.blurple)
    async def promote_button(self, interaction: discord.Interaction, button: Button):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("❌ Гильдия не найдена.", ephemeral=True)
            return

        user = guild.get_member(self.user_id)
        if not user:
            await interaction.response.send_message("❌ Пользователь не найден!", ephemeral=True)
            return

        view = RoleSelectView(user, self.roblox_nick, self.discord_nick, self.avatar_url, "promote")
        await interaction.response.send_message(
            "Выберите роль для **повышения**:",
            view=view,
            ephemeral=True
        )

    @discord.ui.button(label="Понизить", style=discord.ButtonStyle.blurple)
    async def demote_button(self, interaction: discord.Interaction, button: Button):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("❌ Гильдия не найдена.", ephemeral=True)
            return

        user = guild.get_member(self.user_id)
        if not user:
            await interaction.response.send_message("❌ Пользователь не найден!", ephemeral=True)
            return

        view = RoleSelectView(user, self.roblox_nick, self.discord_nick, self.avatar_url, "demote")
        await interaction.response.send_message(
            "Выберите роль для **понижения**:",
            view=view,
            ephemeral=True
        )

    @discord.ui.button(label="Уволить", style=discord.ButtonStyle.danger)
    async def fire_button(self, interaction: discord.Interaction, button: Button):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("❌ Гильдия не найдена.", ephemeral=True)
            return

        user = guild.get_member(self.user_id)
        if not user:
            await interaction.response.send_message("❌ Пользователь не найден!", ephemeral=True)
            return

        try:
            for role in list(user.roles):
                if role.name != "@everyone":
                    try:
                        await user.remove_roles(role)
                    except Exception:
                        pass

            fired_role = guild.get_role(FIRED_ROLE_ID)
            if fired_role:
                try:
                    await user.add_roles(fired_role)
                except Exception:
                    pass

            await send_webhook_notification(
                f"УВОЛЬНЕНИЕ: {self.roblox_nick}",
                self.avatar_url,
                self.roblox_nick,
                self.discord_nick,
                self.user_id
            )

            await interaction.response.send_message(
                f"✅ **{self.roblox_nick}** успешно **уволен**!",
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Ошибка при увольнении: {e}",
                ephemeral=True
            )


class RoleSelectView(View):
    """Селект для выбора роли"""
    def __init__(self, user: discord.Member, roblox_nick: str, discord_nick: str, avatar_url: str, action: str):
        super().__init__(timeout=None)
        self.add_item(RoleSelect(user, roblox_nick, discord_nick, avatar_url, action))


class RoleSelect(discord.ui.Select):
    def __init__(self, user: discord.Member, roblox_nick: str, discord_nick: str, avatar_url: str, action: str):
        self.user = user
        self.roblox_nick = roblox_nick
        self.discord_nick = discord_nick
        self.avatar_url = avatar_url
        self.action = action

        guild = user.guild
        all_roles = [
            role for role in guild.roles
            if role.name != "@everyone" and not role.managed
        ]
        all_roles = sorted(all_roles, key=lambda r: r.position, reverse=True)[:25]

        options = [
            discord.SelectOption(
                label=role.name[:100],
                value=str(role.id),
                emoji="⭐"
            )
            for role in all_roles
        ]

        super().__init__(
            placeholder="Выберите роль...",
            min_values=1,
            max_values=1,
            options=options if options else [
                discord.SelectOption(label="Нет ролей", value="none", emoji="❌")
            ]
        )

    async def callback(self, interaction: discord.Interaction):
        selected_role_id = self.values[0]
        
        if selected_role_id == "none":
            await interaction.response.send_message(
                "❌ На сервере нет ролей для управления!",
                ephemeral=True
            )
            return

        guild = self.user.guild
        role = guild.get_role(int(selected_role_id))
        
        if role is None:
            await interaction.response.send_message("❌ Роль не найдена!", ephemeral=True)
            return

        try:
            if self.action == "promote":
                await self.user.add_roles(role)
                action_text = "повышен"
                action_emoji = ""
            else:
                await self.user.remove_roles(role)
                action_text = "понижен"
                action_emoji = ""

            await send_webhook_notification(
                f"{action_emoji} {action_text.upper()}: {self.roblox_nick} → {role.name}",
                self.avatar_url,
                self.roblox_nick,
                self.discord_nick,
                self.user.id
            )

            await interaction.response.send_message(
                f"✅ **{self.roblox_nick}** {action_text} на должность **{role.name}**!",
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                f"❌ Бот не может выдать роль {role.mention}. "
                f"Убедитесь, что роль бота выше этой роли.",
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(f"❌ Ошибка: {e}", ephemeral=True)


# ==================== ФУНКЦИИ ====================

def generate_test_code(user_id: int) -> str:
    """Генерирует уникальный код для теста и сохраняет в Firebase"""
    code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    
    # Сохраняем в памяти
    test_codes[code] = {
        "user_id": user_id,
        "expires_at": datetime.now().timestamp() + 3600
    }
    
    # Сохраняем в Firebase
    if FIREBASE_ENABLED:
        try:
            ref = db.reference(f'test_codes/{code}')
            ref.set({
                "user_id": user_id,
                "created_at": datetime.now().isoformat(),
                "expires_at": datetime.now().timestamp() + 3600
            })
            print(f"✅ Код {code} сохранён в Firebase")
        except Exception as e:
            print(f"❌ Ошибка сохранения кода в Firebase: {e}")
    
    return code


async def send_webhook_notification(title: str, avatar_url: str, roblox_nick: str, discord_nick: str, user_id: int):
    """Отправка логирования в вебхук"""
    if not WEBHOOK_URL or WEBHOOK_URL == "YOUR_WEBHOOK_URL":
        print("⚠️ Вебхук не настроен, пропускаем отправку")
        return

    async with aiohttp.ClientSession() as session:
        data = {
            "content": f">>> {title}",
            "embeds": [{
                "title": "Информация о сотруднике",
                "color": 3447003,
                "thumbnail": {"url": avatar_url},
                "fields": [
                    {"name": "Ник Roblox", "value": roblox_nick, "inline": True},
                    {"name": "Ник Discord", "value": discord_nick, "inline": True},
                    {"name": "ID Discord", "value": str(user_id), "inline": False},
                    {"name": "Время", "value": datetime.now().strftime("%d.%m.%Y %H:%M:%S"), "inline": True}
                ]
            }]
        }
        try:
            async with session.post(WEBHOOK_URL, json=data) as resp:
                if resp.status == 204:
                    print(f"✅ Вебхук отправлен: {title}")
                else:
                    print(f"⚠️ Ошибка вебхука: {resp.status}")
        except Exception as e:
            print(f"❌ Ошибка при отправке вебхука: {e}")


async def send_test_result_to_user(user_id: int, score: int, accuracy: int, passed: bool):
    """Отправляет результаты теста пользователю в ЛС"""
    try:
        user = await bot.fetch_user(user_id)
        
        embed = discord.Embed(
            color=discord.Color.green() if passed else discord.Color.red(),
            title="РЕЗУЛЬТАТЫ ТЕСТА НА РЕАКЦИЮ"
        )
        embed.add_field(name="Баллы", value=f"{score} / 25", inline=True)
        embed.add_field(name="Точность", value=f"{accuracy}%", inline=True)
        embed.add_field(name="Статус", value="✅ ПРОШЛИ" if passed else "❌ НЕ ПРОШЛИ", inline=False)
        
        if passed:
            embed.description = "Поздравляем! Вы прошли тест и готовы к следующему этапу."
        else:
            embed.description = f"Нужно набрать минимум 25 баллов. Вы набрали {score}."
        
        embed.set_footer(text=f"Тест завершён: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}")
        
        await user.send(embed=embed)
        print(f"✅ Результаты отправлены пользователю {user_id}")
    except Exception as e:
        print(f"❌ Ошибка отправки результатов: {e}")


# ==================== ТЕКСТОВЫЕ КОМАНДЫ ====================

@bot.command(name="панель")
@commands.has_permissions(administrator=True)
async def send_application_panel(ctx: commands.Context):
    """Отправить панель заявок в чат"""
    embed = discord.Embed(
        title="ОСБ АТЛАС",
        description=(
            "**Командующий состав открыл набор в ОСБ \"АТЛАС\"**\n\n"
            "Чтобы подать заявку нажмите кнопку ниже!"
        ),
        color=discord.Color.blue()
    )
    embed.set_footer(text="ОСБ Атлас | Командующий Состав")
    await ctx.send(embed=embed, view=ApplicationPanelView())
    try:
        await ctx.message.delete()
    except Exception:
        pass


@bot.command(name="сотрудник")
@commands.has_permissions(administrator=True)
async def employee_command(ctx: commands.Context, member: Optional[discord.Member] = None):
    """Просмотр информации о сотруднике"""
    if member is None:
        member = ctx.author

    if not isinstance(member, discord.Member):
        await ctx.send("❌ Пользователь не найден на сервере!")
        return

    roblox_nick = "Неизвестно"
    for _, app_data in applications_data.items():
        if app_data["user_id"] == member.id:
            roblox_nick = app_data["roblox_nick"]
            break

    embed = discord.Embed(
        title="Информация о сотруднике",
        color=discord.Color.blue()
    )
    embed.set_thumbnail(
        url=member.avatar.url if member.avatar else member.default_avatar.url
    )

    joined_at = member.joined_at.strftime("%d.%m.%Y") if member.joined_at else "Неизвестно"
    embed.add_field(name="Ник Roblox", value=roblox_nick, inline=True)
    embed.add_field(name="Ник Discord", value=member.mention, inline=True)
    embed.add_field(name="ID", value=member.id, inline=False)
    embed.add_field(name="Присоединился", value=joined_at, inline=True)

    roles_text = ", ".join(
        [r.mention for r in member.roles if r.name != "@everyone"]
    ) or "Нет ролей"
    embed.add_field(name="Роли", value=roles_text, inline=False)

    embed.set_footer(
        text=f"Запрошено: {ctx.author} | {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    )

    view = EmployeeManagementView(
        member.id,
        roblox_nick,
        member.name,
        member.avatar.url if member.avatar else member.default_avatar.url
    )

    await ctx.send(embed=embed, view=view)


@bot.command(name="этап")
async def stage_command(ctx: commands.Context):
    """Команда для выдачи кода на прохождение теста"""
    
    if not isinstance(ctx.author, discord.Member):
        await ctx.send("❌ Команда доступна только на сервере.")
        return
    
    user_roles = [r.id for r in ctx.author.roles]
    if TEST_ROLE_ID not in user_roles:
        await ctx.send(
            f"❌ У вас нет роли для использования этой команды.\n"
            f"Нужна роль: <@&{TEST_ROLE_ID}>"
        )
        return
    
    code = generate_test_code(ctx.author.id)
    
    embed = discord.Embed(
        title="КОД НА ПРОХОЖДЕНИЕ ТЕСТА",
        description="Твой уникальный код для прохождения теста реакции",
        color=discord.Color.blue()
    )
    embed.add_field(name="Код", value=f"`{code}`", inline=False)
    embed.add_field(
        name="Ссылка на тест",
        value=f"Скопируй код и перейди на сайт для теста",
        inline=False
    )
    embed.add_field(name="Действителен", value="1 час", inline=False)
    embed.add_field(name="Требуемо баллов", value="25 баллов для прохождения", inline=False)
    embed.set_footer(text="Не делись кодом с другими!")
    
    try:
        await ctx.author.send(embed=embed)
        await ctx.send(f"✅ Код `{code}` отправлен в ЛС {ctx.author.mention}")
    except Exception as e:
        await ctx.send(f"❌ Не удалось отправить ЛС: {e}")


# ==================== СОБЫТИЯ ====================

@bot.event
async def on_ready():
    activity = discord.Streaming(name="ОСБ Атлас", url="https://www.twitch.tv/dummy")
    await bot.change_presence(
        status=discord.Status.dnd,
        activity=activity
    )

    print("✅ Бот запущен как", bot.user)
    print("✅ Готов к работе!")
    print("✅ Команды: !панель, !сотрудник [@пользователь], !этап")
    print(f"✅ Вебхук: {'✓ Настроен' if WEBHOOK_URL != 'YOUR_WEBHOOK_URL' else '⚠️ НЕ настроен'}")
    print(f"✅ Firebase: {'✓ Подключён' if FIREBASE_ENABLED else '⚠️ НЕ подключён (используется память)'}")


# ==================== ЗАПУСК ====================

if __name__ == "__main__":
    if TOKEN == "YOUR_BOT_TOKEN" or TOKEN == "ТВОЙ_ТОКЕН_СЮДА":
        print("❌ ОШИБКА: Установи свой токен бота!")
        print("Замени 'ТВОЙ_ТОКЕН_СЮДА' на реальный токен из Discord Developer Portal")
    else:
        print("🚀 Запуск Discord бота...")
        bot.run(TOKEN)
