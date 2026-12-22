from importlib.metadata import metadata

from harness import check, instead, says

APP = "import flask, os\napp = flask.Flask('x')\n"
CAPTURE = """
import werkzeug.serving
seen = []
werkzeug.serving.run_simple = lambda host, port, app, **kw: seen.append((host, port))
"""


@check("bound-host")
def bound_host():
    code = (
        APP
        + CAPTURE
        + """
app.config['SERVER_NAME'] = 'localhost:1234'
app.run()
print(seen == [('localhost', 1234)])
"""
    )
    return says(code) == "True"


@check("subdomains")
def subdomains():
    code = """
import flask
def status(name):
    app = flask.Flask('x', subdomain_matching=True)
    app.config['SERVER_NAME'] = name
    app.add_url_rule('/', 'a', lambda: 'ok', subdomain='api')
    return app.test_client().get('/', base_url='http://api.example.test').status_code
print(status('example.test') == 200 and status(None) != 200)
"""
    return says(code) == "True"


@check("url-for")
def url_for():
    code = (
        APP
        + """
app.config['SERVER_NAME'] = 'example.test'
app.add_url_rule('/', 'index', lambda: 'ok')
with app.app_context():
    print(flask.url_for('index') == 'http://example.test/')
"""
    )
    return says(code) == "True"


@check("python-version")
def python_38():
    return metadata("flask")["Requires-Python"] == ">=3.8"


@instead("python-version")
def python_39():
    return metadata("flask")["Requires-Python"] == ">=3.9"


@check("cookie-domain")
def cookie_domain():
    code = (
        APP
        + """
app.secret_key = 'k'
def view():
    flask.session['a'] = 1
    return 'ok'
app.add_url_rule('/', 'v', view)
cookie = app.test_client().get('/').headers['Set-Cookie']
print('session=' in cookie and 'Domain=' not in cookie)
"""
    )
    return says(code) == "True"


@check("max-content")
def max_content():
    code = (
        APP
        + """
app.config['MAX_CONTENT_LENGTH'] = 10
app.add_url_rule('/', 'v', lambda: flask.request.get_data(), methods=['POST'])
print(app.test_client().post('/', data=b'x' * 100).status_code)
"""
    )
    return says(code) == "413"


@check("dotenv")
def dotenv():
    code = (
        APP
        + CAPTURE
        + """
app.add_url_rule('/', 'v', lambda: 'ok')
app.test_client().get('/')
before = 'FROM_FILE' in os.environ
app.run()
print(not before and os.environ.get('FROM_FILE') == '1')
"""
    )
    return says(code, files={".env": "FROM_FILE=1\n"}) == "True"


@check("secret-key")
def secret_key():
    code = """
import flask
def status(key):
    app = flask.Flask('x')
    app.secret_key = key
    def view():
        flask.session['a'] = 1
        return 'ok'
    app.add_url_rule('/', 'v', view)
    response = app.test_client().get('/')
    return response.status_code, 'session=' in response.headers.get('Set-Cookie', '')
print(status('k') == (200, True) and status(None)[0] == 500)
"""
    return says(code) == "True"
