import smtplib
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

def send_email(to_email, subject, body, 
               from_email=None, 
               app_password=None,
               smtp_server='smtp.gmail.com',
               smtp_port=587):
#     EMAIL_USER='kennetholsen87@gmail.com'
# EMAIL_PASS='ijekoqxebzzcpkzr'
    """
    Send an email using Gmail SMTP.
    
    Args:
        to_email (str): Recipient email address
        subject (str): Email subject line
        body (str): Email body content (plain text)
        from_email (str, optional): Sender email address. If None, uses EMAIL_USER from .env
        app_password (str, optional): Gmail app password. If None, uses EMAIL_PASS from .env
        smtp_server (str, optional): SMTP server address. Defaults to 'smtp.gmail.com'
        smtp_port (int, optional): SMTP server port. Defaults to 587
    
    Returns:
        bool: True if email was sent successfully, False otherwise
    """
    try:
        # Get credentials from environment variables if not provided
        if from_email is None:
            from_email = os.getenv('EMAIL_USER')
            if not from_email:
                print("❌ EMAIL_USER not found in environment variables")
                return False
        
        if app_password is None:
            app_password = os.getenv('EMAIL_PASS')
            if not app_password:
                print("❌ EMAIL_PASS not found in environment variables")
                return False
        # === Create the message ===
        msg = MIMEMultipart()
        msg['From'] = from_email
        msg['To'] = to_email
        msg['Subject'] = subject
        
        # Add plain-text body with UTF-8 encoding
        msg.attach(MIMEText(body, 'plain', 'utf-8'))
        
        # === Send the message ===
        server = smtplib.SMTP(smtp_server, smtp_port)
        server.ehlo()
        server.starttls()
        server.login(from_email, app_password)
        server.send_message(msg)
        server.quit()
        
        print("✅ Email sent successfully.")
        return True
        
    except Exception as e:
        print(f"❌ Failed to send email: {e}")
        return False


# Example usage (can be removed or commented out):
if __name__ == "__main__":
    # Test the function
    test_result = send_email(
        to_email='kennetholsen87@gmail.com',
        subject='Hello from Python',
        body='This is a test email sent using the refactored send_email function.'
    )
    
    if test_result:
        print("Test email completed successfully!")
    else:
        print("Test email failed!")
