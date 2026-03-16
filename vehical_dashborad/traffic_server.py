from flask import Flask, request, jsonify, render_template
from datetime import datetime

app = Flask(__name__)
data_store = []  # store incoming vehicle data (capped at MAX_STORE_SIZE)
MAX_STORE_SIZE = 100  # Prevent memory leak: keep only the last 100 entries

# Green time boundaries
MIN_GREEN = 5   # Minimum green time per lane (seconds)
MAX_GREEN = 45  # Maximum green time per lane (seconds)








def calculate_green_time():
    if not data_store:
        return {}

    latest = {}

    # Get latest data per lane
    for item in data_store:
        latest[item['lane']] = item['vehicle_density']

    total_density = sum(latest.values())

    # If no traffic — give equal minimum green to all
    if total_density == 0:
        return {lane: MIN_GREEN for lane in latest}

    green_time = {}

    # Allocate green time proportionally (Single Agent decision)
    for lane, density in latest.items():
        raw_time = round((density / total_density) * 60)
        # Apply min/max bounds to prevent starvation
        green_time[lane] = max(MIN_GREEN, min(MAX_GREEN, raw_time))

    return green_time










# Latest simulation metrics for Admin View
simulation_data = {}

# Receive live data (POST)
@app.route('/update', methods=['POST'])
def update_data():
    data = request.get_json()
    
    # Handle detailed simulation stats from TraCI
    if data.get("type") == "simulation_stats":
        tl_id = data.get("tl_id")
        simulation_data[tl_id] = data
        return jsonify({"status": "success", "message": "Simulation data updated"}), 200

    # Handle standard YOLO data
    data['received_at'] = datetime.now().strftime("%H:%M:%S")
    data_store.append(data)

    # Prevent memory leak: trim old entries
    while len(data_store) > MAX_STORE_SIZE:
        data_store.pop(0)

    green = calculate_green_time()
    # print(f"[SERVER RECEIVED] {data}")
    return jsonify({"status": "success", "message": "Data received"}), 200

# Get cumulative simulation stats for Admin View
@app.route('/get_live_stats', methods=['GET'])
def get_live_stats():
    return jsonify(simulation_data), 200
   
# Send stored data (GET)
@app.route('/view', methods=['GET'])
def view_data():
    return jsonify(data_store), 200

@app.route('/green', methods=['GET'])
def green_time():
    green = calculate_green_time()
    return jsonify(green), 200

# Frontend routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/admin')
def admin():
    return render_template('admin.html')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)

