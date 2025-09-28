# Jupyter Notebook Configuration for Docker Environment

c = get_config()

# Network settings
c.NotebookApp.ip = '0.0.0.0'
c.NotebookApp.port = 8888
c.NotebookApp.open_browser = False
c.NotebookApp.allow_root = True

# Security settings
c.NotebookApp.token = 'tracker123'
c.NotebookApp.password = ''
c.NotebookApp.allow_origin = '*'
c.NotebookApp.allow_remote_access = True

# Directory settings
c.NotebookApp.notebook_dir = '/app'
c.NotebookApp.allow_password_change = True

# Enable extensions
c.NotebookApp.nbserver_extensions = {
    'jupyter_nbextensions_configurator': True,
}

# Logging
c.Application.log_level = 'INFO'

# Kernel settings
c.KernelManager.autorestart = True