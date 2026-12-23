
import getpass
import oracledb


def test_oracle_connection():
    username = input("Oracle username: ").strip()
    password = getpass.getpass("Oracle password: ")

    dsn = "localhost:1521/xepdb1"

    try:
        with oracledb.connect(
            user=username,
            password=password,
            dsn=dsn
        ) as connection:

            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT
                        SYS_CONTEXT('USERENV', 'DB_NAME'),
                        SYS_CONTEXT('USERENV', 'SERVICE_NAME'),
                        USER
                    FROM DUAL
                """)

                result = cursor.fetchone()

                print("\nOracle connection successful!")
                print("Database:", result[0])
                print("Service:", result[1])
                print("Connected user:", result[2])

    except oracledb.Error as error:
        print("Oracle connection failed:", error)


if __name__ == "__main__":
    test_oracle_connection()
