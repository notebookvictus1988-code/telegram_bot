from aiogram.fsm.state import State, StatesGroup


class ApplicationStates(StatesGroup):
    """Состояния (FSM) пошагового оформления заявки на виртуальную кассу."""

    waiting_tax_id = State()
    waiting_phone = State()
    waiting_connection_type = State()
    waiting_doc_choice = State()
    waiting_cadastre_1 = State()
    waiting_cadastre_2 = State()
    waiting_lease_doc = State()
    waiting_location = State()
    confirming = State()