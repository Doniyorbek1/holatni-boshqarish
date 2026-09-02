from aiogram.fsm.state import State, StatesGroup

class AddHabitFSM(StatesGroup):
    title = State()             # Odat nomi
    habit_type = State()        # Challenge yoki Skill
    check_in_time = State()     # So'rash vaqti (Challenge uchun)
    required_energy = State()   # Energiya darajasi (Skill uchun)
    resource_url = State()      # Yangi: Havola / Sayt linki (faqat Skill uchun)
    target_days = State()       # Davomiyligi (kun)