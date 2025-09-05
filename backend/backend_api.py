from flask import Flask, request, jsonify
import json
from flask_cors import CORS
import threading
import time

app = Flask(__name__)
CORS(app)

# Estado compartilhado do elevador
def load_passengers():
    with open("passageiros2.json", "r", encoding="utf-8") as f:
        passengers = json.load(f)
    # Adiciona campos necessários para o estado
    for p in passengers:
        p["current_floor"] = 0
        p["in_elevator"] = False
    return passengers

state = {
    "current_floor": 0,
    "target_floor": 0,
    "moving": False,
    "direction": "stopped",
    "passengers": load_passengers(),
    "log": [],
    "auto_mode": False
}
lock = threading.Lock()

def elevator_thread():
    global first_run
    first_run = True
    returning_to_zero = False
    while True:
        lock.acquire()
        # Pausa inicial de 5 segundos para visualizar as bolinhas no térreo
        if first_run and state.get("auto_mode") and state["passengers"]:
            first_run = False
            lock.release()
            time.sleep(1)
            # Ordena os passageiros por destino antes de embarcar
            lock.acquire()
            state["passengers"].sort(key=lambda p: p["destiny_floor"])
            for passenger in state["passengers"]:
                passenger["in_elevator"] = True
            lock.release()
            continue
        # Modo automático: processa passageiros
        if state.get("auto_mode") and any(p["in_elevator"] for p in state["passengers"]):
            # Encontra o próximo passageiro a ser desembarcado
            next_idx = None
            for idx, passenger in enumerate(state["passengers"]):
                if passenger["in_elevator"]:
                    next_idx = idx
                    break
            if next_idx is not None:
                passenger = state["passengers"][next_idx]
                target = passenger["destiny_floor"]
                if state["current_floor"] < target:
                    state["current_floor"] += 1
                    state["direction"] = "up"
                    pause = 1
                elif state["current_floor"] > target:
                    state["current_floor"] -= 1
                    state["direction"] = "down"
                    pause = 1
                else:
                    # Desembarca passageiro após 1 segundo
                    time.sleep(1)
                    passenger["in_elevator"] = False
                    passenger["current_floor"] = target
                    state["log"].append(f"Elevador levou {passenger['name']} ao andar {target}")
                    state["direction"] = "stopped"
                    pause = 2  # Pausa de 2 segundos ao chegar
            else:
                pause = 1
        # Após desembarcar todos, retorna ao térreo
        elif state.get("auto_mode") and not any(p["in_elevator"] for p in state["passengers"]):
            if state["current_floor"] > 0:
                state["current_floor"] -= 1
                state["direction"] = "down"
                pause = 1
                returning_to_zero = True
            elif state["current_floor"] < 0:
                state["current_floor"] += 1
                state["direction"] = "up"
                pause = 1
                returning_to_zero = True
            elif state["current_floor"] == 0 and returning_to_zero:
                state["direction"] = "stopped"
                state["auto_mode"] = False
                state["log"].append("Simulação finalizada. Elevador voltou ao térreo.")
                # Não restaura passageiros aqui, só ao reset
                returning_to_zero = False
                pause = 1
            else:
                pause = 1
        # Modo manual
        elif state["moving"]:
            if state["current_floor"] < state["target_floor"]:
                state["current_floor"] += 1
                state["direction"] = "up"
                pause = 1
            elif state["current_floor"] > state["target_floor"]:
                state["current_floor"] -= 1
                state["direction"] = "down"
                pause = 1
            else:
                state["moving"] = False
                state["direction"] = "stopped"
                state["log"].append(f"Elevador chegou ao andar {state['current_floor']}")
                pause = 1
        else:
            state["direction"] = "stopped"
            pause = 1
        lock.release()
        time.sleep(pause)

threading.Thread(target=elevator_thread, daemon=True).start()

@app.route('/api/state')
def get_state():
    lock.acquire()
    # Garante que o campo 'people' seja enviado e que 'target_floor' seja o destino atual
    resp_data = dict(state)
    resp_data["people"] = state["passengers"]
    # No modo automático, atualiza target_floor para o destino do passageiro atual
    if state.get("auto_mode") and state["passengers"]:
        resp_data["target_floor"] = state["passengers"][0]["destiny_floor"]
    resp = jsonify(resp_data)
    lock.release()
    return resp

@app.route('/api/call_elevator', methods=['POST'])
def call_elevator():
    data = request.json
    floor = data.get('floor', 0)
    lock.acquire()
    state["target_floor"] = floor
    state["moving"] = True
    state["log"].append(f"Elevador chamado para o andar {floor}")
    lock.release()
    return jsonify({"status": "success", "target_floor": floor})

@app.route('/api/add_passenger', methods=['POST'])
def add_passenger():
    data = request.json
    # Aceita tanto um passageiro quanto uma lista de passageiros
    passengers = data.get('people') or [data]
    lock.acquire()
    for p in passengers:
        name = p.get('name', p.get('id'))
        destiny_floor = p.get('destiny_floor', p.get('target_floor'))
        passenger = Passenger(name, destiny_floor)
        state["passengers"].append({
            "name": name,
            "destiny_floor": destiny_floor,
            "current_floor": 0,
            "in_elevator": False
        })
        state["log"].append(f"Passageiro {name} adicionado, destino: andar {destiny_floor}")
    lock.release()
    return jsonify({"status": "success"})

@app.route('/api/reset', methods=['POST'])
def reset():
    lock.acquire()
    state["current_floor"] = 0
    state["target_floor"] = 0
    state["moving"] = False
    state["direction"] = "stopped"
    state["passengers"] = load_passengers()
    state["log"] = []
    state["auto_mode"] = False
    global first_run
    first_run = True
    lock.release()
    return jsonify({"status": "success"})

@app.route('/api/start_auto', methods=['POST'])
def start_auto():
    lock.acquire()
    state["auto_mode"] = True
    state["log"].append("Simulação automática iniciada")
    lock.release()
    return jsonify({"status": "auto_started"})

@app.route('/api/stop_auto', methods=['POST'])
def stop_auto():
    lock.acquire()
    state["auto_mode"] = False
    state["log"].append("Simulação automática parada")
    lock.release()
    return jsonify({"status": "auto_stopped"})

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0")
