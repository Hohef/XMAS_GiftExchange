import smtplib
from email.mime.text import MIMEText

def SendEmail(sender:str, password: str, receiver: str, message: str):
    # Create SMTP session
    s = smtplib.SMTP('server2.hohef.com',587)
    # Start TLS for security
    s.starttls()
    # Authentication
    s.login(sender,password)
    # Send the email
    s.sendmail(sender, receiver, message)
    # Terminate the session
    s.quit()

def get_SMTP_connection(server:str, sender:str, password: str):
    try:
        print(f"SMTP: Connecting to {server}")
        # Create SMTP session
        #s = smtplib.SMTP(server,587,timeout=10)
        s = smtplib.SMTP(server)
        #s.set_debuglevel(1)
        #s.connect('mail.hohef.com',587)
        s.connect(server,587)
        # Start TLS for security
        s.starttls()
        # Authentication
        s.login(sender,password)
    except Exception as e:
        print(e)
        return None

    return s

def send_SMTP_email(sender:str, receiver:str, message: str,s):
    if s is None:
        return False

    # Send the email
    response = s.sendmail(sender, receiver, message)

    if response:
        print ("Some Recipients were refused:",response)
        return False
    else:
        return True

def close_SMTP_connection(s):
    s.quit()

