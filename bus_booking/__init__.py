import pymysql

# Make PyMySQL work as MySQLdb
pymysql.install_as_MySQLdb()

# Tell Django to accept PyMySQL version
pymysql.version_info = (2, 2, 1, "final", 0)  