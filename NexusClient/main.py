import discord
from discord.ext import commands
from discord import app_commands
import io

# --- Configuración de Datos ---
server_config = {
    "image_url": None,
    "categories": [], 
    "transcript_channel": None 
}

class SupplyBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        # Registramos las vistas para que sean persistentes
        self.add_view(TicketSystemView())
        self.add_view(TicketControlView())
        await self.tree.sync()

bot = SupplyBot()

# --- Modales para Funciones Especiales ---

class TransferModal(discord.ui.Modal, title="Transferir Ticket"):
    user_id = discord.ui.TextInput(label="ID del Usuario a transferir", placeholder="Pega el ID aquí...")
    
    async def on_submit(self, interaction: discord.Interaction): # CORREGIDO: Añadido 'def'
        try:
            target_user = await interaction.guild.fetch_member(int(self.user_id.value))
            await interaction.channel.set_permissions(target_user, view_channel=True, send_messages=True)
            await interaction.response.send_message(f"✅ Ticket transferido a {target_user.mention}")
        except Exception as e:
            await interaction.response.send_message(f"❌ Error: Asegúrate de usar un ID válido.", ephemeral=True)

class ImageModal(discord.ui.Modal, title="Configurar Imagen"):
    url = discord.ui.TextInput(label="URL de la imagen", placeholder="https://vínculo-a-la-foto.png")
    
    async def on_submit(self, interaction: discord.Interaction):
        server_config["image_url"] = self.url.value
        await interaction.response.send_message("✅ Imagen del bot actualizada correctamente.", ephemeral=True)

# --- Vistas del Sistema de Tickets ---

class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Cerrar", style=discord.ButtonStyle.danger, custom_id="close_tkt")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("Generando transcript y cerrando canal...")
        
        log_content = f"Transcript de Supply Tickets - Canal: {interaction.channel.name}\n"
        async for message in interaction.channel.history(limit=500, oldest_first=True):
            log_content += f"[{message.created_at.strftime('%Y-%m-%d %H:%M')}] {message.author}: {message.content}\n"
        
        file = discord.File(io.BytesIO(log_content.encode()), filename=f"transcript-{interaction.channel.name}.txt")
        
        try:
            await interaction.user.send(content="Copia de tu ticket:", file=file)
        except:
            pass
        
        await interaction.channel.delete()

    @discord.ui.button(label="Reclamar", style=discord.ButtonStyle.success, custom_id="claim_tkt")
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(f"📌 Ticket reclamado por {interaction.user.mention}")
        button.disabled = True
        await interaction.message.edit(view=self)

    @discord.ui.button(label="Transferir", style=discord.ButtonStyle.secondary, custom_id="trans_tkt")
    async def transfer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TransferModal())

    @discord.ui.button(label="Asignar Categoría", style=discord.ButtonStyle.secondary, custom_id="assign_cat")
    async def assign(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not server_config["categories"]:
            return await interaction.response.send_message("No hay categorías configuradas.", ephemeral=True)
        
        view = discord.ui.View()
        select = discord.ui.Select(placeholder="Elige nueva categoría")
        
        for cat in server_config["categories"]:
            select.add_option(label=cat['name'], emoji=cat['emoji'])
        
        async def select_callback(inter: discord.Interaction):
            new_cat = select.values[0]
            try:
                await inter.channel.edit(name=f"ticket-{new_cat}-{inter.user.name}")
                await inter.response.send_message(f"Categoría cambiada a: **{new_cat}**", ephemeral=True)
            except:
                await inter.response.send_message("Error al renombrar el canal.", ephemeral=True)
        
        select.callback = select_callback
        view.add_item(select)
        await interaction.response.send_message("Selecciona la nueva categoría:", view=view, ephemeral=True)

class TicketSystemView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.update_select()

    def update_select(self):
        self.clear_items()
        if not server_config["categories"]:
            return

        options = []
        for cat in server_config["categories"]:
            options.append(discord.SelectOption(
                label=cat['name'], 
                emoji=cat['emoji'], 
                description=cat['description']
            ))

        select = discord.ui.Select(
            placeholder="Selecciona una categoría para abrir un ticket",
            options=options,
            custom_id="ticket_select_main"
        )
        select.callback = self.callback
        self.add_item(select)

    async def callback(self, interaction: discord.Interaction):
        cat_name = interaction.data['values'][0]
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True),
            interaction.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True)
        }
        
        channel = await interaction.guild.create_text_channel(
            name=f"ticket-{cat_name}-{interaction.user.name}",
            overwrites=overwrites
        )
        
        embed = discord.Embed(
            title=f"Soporte: {cat_name}", 
            description=f"Bienvenido {interaction.user.mention}. Describe tu duda.", 
            color=discord.Color.blue()
        )
        if server_config["image_url"]:
            embed.set_image(url=server_config["image_url"])
        
        await channel.send(embed=embed, view=TicketControlView())
        await interaction.response.send_message(f"✅ Ticket creado: {channel.mention}", ephemeral=True)

# --- Comandos Slash ---

@bot.tree.command(name="dashboard", description="Panel de control para el dueño")
async def dashboard(interaction: discord.Interaction):
    if interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("Solo el dueño puede usar esto.", ephemeral=True)

    embed = discord.Embed(title="⚙️ Supply Tickets Dashboard", color=discord.Color.gold())
    embed.add_field(name="Categorías", value=str(len(server_config['categories'])), inline=True)
    embed.add_field(name="Imagen", value="Configurada" if server_config['image_url'] else "No establecida", inline=True)

    class DashButtons(discord.ui.View):
        @discord.ui.button(label="Cambiar Imagen", style=discord.ButtonStyle.secondary)
        async def set_img(self, inter: discord.Interaction, button: discord.ui.Button):
            await inter.response.send_modal(ImageModal())

    await interaction.response.send_message(embed=embed, view=DashButtons(), ephemeral=True)

@bot.tree.command(name="add_category", description="Añade una categoría al sistema")
async def add_category(interaction: discord.Interaction, nombre: str, emoji: str, info: str):
    if interaction.user.id != interaction.guild.owner_id:
        return await interaction.response.send_message("No tienes permiso.", ephemeral=True)
    
    server_config["categories"].append({"name": nombre, "emoji": emoji, "description": info})
    await interaction.response.send_message(f"✅ Categoría `{nombre}` añadida.", ephemeral=True)

@bot.tree.command(name="setup_tickets", description="Despliega el panel de tickets")
async def setup_tickets(interaction: discord.Interaction):
    if not server_config["categories"]:
        return await interaction.response.send_message("Primero añade categorías con `/add_category`", ephemeral=True)
        
    embed = discord.Embed(title="📩 Centro de Soporte", description="Elige una opción debajo para contactar con el equipo.", color=discord.Color.green())
    if server_config["image_url"]:
        embed.set_image(url=server_config["image_url"])
    
    await interaction.channel.send(embed=embed, view=TicketSystemView())
    await interaction.response.send_message("Panel enviado.", ephemeral=True)

# RECUERDA: Regenera tu token si lo compartiste
bot.run("MTQ1OTI4NDI1NjU5MjIzNjU5NA.GwKOnq.14jY3x0OFeSBciL9ooBPMQyLVFvCCX9A5SE9Wk")