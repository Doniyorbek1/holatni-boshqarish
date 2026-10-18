from aiogram.fsm.state import State, StatesGroup

class AddHabitFSM(StatesGroup):
    title = State()             # Odat nomi
    habit_type = State()        # Challenge yoki Skill
    frequency = State()         # Qaytarilish tartibi (Har kuni, Kun ora, Toq, Juft, Haftada 1)
    check_in_time = State()     # So'rash vaqti (Challenge uchun)
    required_energy = State()   # Energiya darajasi (Skill uchun)
    resource_url = State()      # Havola / Sayt linki (faqat Skill uchun)
    target_days = State()       # Davomiyligi (kun)

class EditHabitFSM(StatesGroup):
    habit_id = State()
    waiting_title = State()
    waiting_time = State()
    waiting_energy = State()
    waiting_url = State()
    waiting_frequency = State()
    waiting_days = State()