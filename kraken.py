from flask import Flask, render_template, request, jsonify, send_from_directory
import requests
from datetime import datetime
import os
import configparser

app = Flask(__name__)

class GrafanaAPI:
    sorted_alerts = []
    error_alerts = []
    normal_alerts = []
    sound_enabled = True
    config = configparser.ConfigParser()
    config.sections()
    config.read('./conf/kraken.conf')
    system_name = str(config['OPTIONS']['system_name'])
    hostname_grafana = str(config['OPTIONS']['hostname_grafana'])
    protocol = str(config['OPTIONS']['protocol'])
    port_grafana = int(config['OPTIONS']['port_grafana'])
    api_key = str(config['OPTIONS']['api_key'])
    retryes_connect = int(config['OPTIONS']['retryes_connect'])
    alertSound = str(config['OPTIONS']['alertSound'])
    resolveSound = str(config['OPTIONS']['resolveSound'])
    voice_generator = str(config['OPTIONS']['voice_generator'])
    voice_volume = float(config['OPTIONS']['voice_volume'])
    voice_rate = int(config['OPTIONS']['voice_rate'])
    voice_id = int(config['OPTIONS']['voice_id'])
    exclude_list = str(config['OPTIONS']['exclude_list'])
    check_interval = int(config['OPTIONS']['check_interval'])
    repead_count = int(config['OPTIONS']['repead_count'])
    log_level = int(config['OPTIONS']['log_level'])
    backap_log_files = int(config['OPTIONS']['backap_log_files'])
    size_log_files = int(config['OPTIONS']['size_log_files'])

    def __init__(self):
        self.base_url = self.protocol + '://' + self.hostname_grafana
        self.headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'Host': self.hostname_grafana
        }

    def get_alerts(self):
        """Получить список всех алертов"""
        try:
            url = f"{self.base_url}/api/prometheus/grafana/api/v1/alerts"
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching alerts: {e}")
            return []

    def get_alert_rules(self):
        """Получить правила алертов (для Grafana 10+)"""
        try:
            url = f"{self.base_url}/api/v1/ruler/grafana/api/v1/rules"
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching alert rules: {e}")
            return {}


# Инициализация API клиента
grafana = GrafanaAPI()

@app.route('/')
def index():
    """Главная страница со списком алертов"""
    alerts = grafana.get_alerts()
    # Обрабатываем данные алертов
    processed_alerts = []
    for index, alert in enumerate(alerts['data']['alerts']):
        processed_alert = {
            'id': index,
            'rule_uid': alert['labels'].get('rule_uid', ''),
            'uid': alert['labels'].get('uid', alert['annotations'].get('__dashboardUid__', 'unknown')),
            'name': alert['labels']['alertname'],
            'state': alert.get('state'),
            'activeAt': format_timestamp(alert.get('activeAt')),
            'dashboardId': alert['annotations'].get('__dashboardUid__', 'unknown'),
            'message': alert['annotations'].get('Error', ' ') + alert['annotations'].get('description', ' ') + '. ' + alert['annotations'].get('summary', ' '),
            'value': alert.get('value'),
            'panelId': alert['annotations'].get('__panelId__', 'unknown'),
            'url': f"{grafana.base_url}/d/{alert['annotations'].get('__dashboardUid__')}" if alert['annotations'].get('__dashboardUid__') else '#',
            'json': alert
        }
        processed_alerts.append(processed_alert)

    # Сортируем по состоянию и дате
    error_alerts = []
    normal_alerts = []
    for i in processed_alerts:
        if i['state'] == 'Normal':
            normal_alerts.append(i)
    for i in processed_alerts:
        if i['state'] != 'Normal':
            error_alerts.append(i)
    error_alerts.sort(key=lambda x: (x['activeAt']), reverse=True)
    normal_alerts.sort(key=lambda x: (x['activeAt']), reverse=True)
    grafana.error_alerts = error_alerts
    grafana.normal_alerts = normal_alerts
    grafana.sorted_alerts = error_alerts + normal_alerts
    return render_template('alerts.html',
                           alerts=grafana.sorted_alerts,
                           total_alerts=len(grafana.sorted_alerts),
                           error_alerts=len(grafana.error_alerts),
                           normal_alerts=len(grafana.normal_alerts),
                           sound_enabled=grafana.sound_enabled,
                           alert_sound=grafana.alertSound,
                           resolve_sound=grafana.resolveSound,
                           check_interval=grafana.check_interval,
                           last_update=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))


@app.route('/api/alerts')
def api_alerts():
    """JSON API endpoint для алертов"""
    alerts = grafana.get_alerts()
    return jsonify(alerts)

@app.route('/alert/<alert_id>')
def alert_detail(alert_id):
    """Детальная страница алерта"""
    alert = {}
    for i in grafana.sorted_alerts:
        if i['id'] == int(alert_id):
            alert = i
    if not alert:
        return render_template('error.html', message=f"Alert {alert_id} not found"), 404
    return render_template('alert_detail.html', alert=alert)

@app.route('/dashboard')
def dashboard():
    """Дашборд со статистикой алертов"""
    alerts = grafana.get_alerts()

    # Статистика по состояниям
    states = {}
    for alert in alerts['data']['alerts']:
        state = alert.get('state', 'unknown')
        states[state] = states.get(state, 0) + 1

    return render_template('dashboard.html',
                           states=states,
                           total_alerts=len(alerts['data']['alerts']),
                           last_update=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

@app.route('/sound/alert')
def api_alert_stats():
    """API для получения статистики алертов"""
    return jsonify({
        'total_alerts': len(grafana.sorted_alerts),
        'alerting_count': len(grafana.error_alerts),
        'should_play_sound': grafana.sound_enabled,
        'last_update': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    })

@app.route('/toggle_sound', methods=['POST'])
def toggle_sound():
    """Включить/выключить звуковые уведомления"""
    grafana.sound_enabled = not grafana.sound_enabled
    return jsonify({'sound_enabled': grafana.sound_enabled})

@app.route('/sound/<filename>')
def serve_sound(filename):
    """Отдача звуковых файлов"""
    return send_from_directory(os.path.join(app.root_path, 'media', 'sounds'), filename)

def format_timestamp(timestamp_str):
    """Форматирование временной метки"""
    if not timestamp_str:
        return None
    try:
        # Парсим ISO формат
        dt = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
        return dt.strftime('%Y-%m-%d %H:%M:%S')
    except (ValueError, AttributeError):
        return timestamp_str


@app.template_filter('alert_badge_class')
def alert_badge_class(state):
    """Фильтр для CSS классов по состоянию алерта"""
    classes = {
        'alerting': 'badge-danger',
        'ok': 'badge-success',
        'pending': 'badge-warning',
        'no_data': 'badge-secondary',
        'paused': 'badge-info'
    }
    return classes.get(state, 'badge-warning')

@app.template_filter('alert_row_class')
def alert_row_class(state):
    """Фильтр для CSS классов строк таблицы"""
    classes = {
        'alerting': 'table-danger',
        'ok': 'table-success',
        'normal': 'table-success',
        'pending': 'table-warning',
        'nodata': 'table-warning',
        'error': 'table-danger'
    }
    return classes.get(state, 'table-warning')


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)