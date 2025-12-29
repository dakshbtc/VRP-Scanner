"""
Upstox authentication helper module.

Provides functions for Upstox OAuth authentication and token management.
Used by Celery tasks for automated token refresh.
"""

import os
import time
import urllib.parse
from typing import Optional

import upstox_client
from upstox_client.rest import ApiException


# API version for LoginApi.token
API_VERSION = "2.0"


def get_config_from_env():
    """
    Read Upstox OAuth config from environment.
    
    Note: client_id uses UPSTOX_API_KEY (as per Upstox API requirements).

    Required:
      - UPSTOX_API_KEY (used as client_id)
      - UPSTOX_CLIENT_SECRET
      - UPSTOX_REDIRECT_URI
    """
    import config
    
    # client_id is the same as UPSTOX_API_KEY
    client_id = config.UPSTOX_API_KEY
    client_secret = config.UPSTOX_SECRET_KEY
    redirect_uri = config.UPSTOX_REDIRECT_URI

    if not client_id or not client_secret or not redirect_uri:
        print("❌ Missing one or more env vars: UPSTOX_API_KEY (client_id), UPSTOX_SECRET_KEY, UPSTOX_REDIRECT_URI")
        return None, None, None

    return client_id, client_secret, redirect_uri


def get_login_url() -> Optional[str]:
    """
    Get the Upstox OAuth login URL.
    
    Returns:
        Login URL string if config is valid, None otherwise
    """
    client_id, _, redirect_uri = get_config_from_env()
    if not client_id or not redirect_uri:
        return None

    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": "vrp_scanner",  # optional
    }
    qs = urllib.parse.urlencode(params)
    url = f"https://api.upstox.com/v2/login/authorization/dialog?{qs}"
    
    # Debug: Show the login URL (mask sensitive data)
    debug_url = url.replace(client_id, client_id[:10] + "..." + client_id[-4:] if len(client_id) > 14 else "***")
    print(f"   Login URL: {debug_url}")
    
    return url


def exchange_code_for_token(auth_code: str) -> Optional[str]:
    """
    Exchange an authorization code for an access_token using LoginApi.token().

    Args:
        auth_code: Authorization code from OAuth redirect
        
    Returns:
        Access token string if successful, None otherwise
    """
    client_id, client_secret, redirect_uri = get_config_from_env()
    if not client_id or not client_secret or not redirect_uri:
        print("❌ Missing Upstox OAuth configuration")
        return None

    # Debug: Show values being used (mask sensitive data)
    print(f"   Using client_id: {client_id[:10]}...{client_id[-4:] if len(client_id) > 14 else '***'}")
    print(f"   Using redirect_uri: {redirect_uri}")

    api_instance = upstox_client.LoginApi()

    try:
        resp = api_instance.token(
            API_VERSION,
            code=auth_code,
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
            grant_type="authorization_code",
        )

        data = resp.to_dict() if hasattr(resp, "to_dict") else resp
        access_token = data.get("access_token") if isinstance(data, dict) else None

        if not access_token:
            print("❌ access_token not found in response")
            return None

        return access_token
    except ApiException as e:
        error_body = e.body if hasattr(e, 'body') else str(e)
        print(f"❌ Exception when calling LoginApi->token: {error_body}")
        
        # Check for specific error codes
        if isinstance(error_body, str) and "UDAPI100068" in error_body:
            print("\n⚠️  Error UDAPI100068: client_id or redirect_uri mismatch")
            print("   Common issues:")
            print("   1. client_id (UPSTOX_API_KEY) doesn't match your Upstox app registration")
            print("   2. redirect_uri doesn't EXACTLY match what's registered (check for:")
            print("      - http vs https")
            print("      - trailing slashes")
            print("      - port numbers")
            print("      - exact path matching)")
            print(f"\n   Current redirect_uri: {redirect_uri}")
            print("   💡 Verify these values match exactly in your Upstox app settings")
        
        return None
    except Exception as e:
        print(f"❌ Unexpected error while exchanging code for token: {e}")
        import traceback
        traceback.print_exc()
        return None


def get_access_token_automated(headless_mode: bool = False, timeout: int = 300) -> Optional[str]:
    """
    Automatically get access token using Selenium browser automation.
    
    Opens the Upstox login page in a browser, waits for user to log in manually,
    then automatically captures the auth code from the redirect URL and exchanges
    it for an access token.
    
    Args:
        headless_mode: Run browser in headless mode (default: False)
        timeout: Maximum time to wait for login and redirect (seconds, default: 300)
        
    Returns:
        Access token if successful, None otherwise
    """
    client_id, client_secret, redirect_uri = get_config_from_env()
    if not client_id or not client_secret or not redirect_uri:
        return None
    
    # Check if Selenium Grid URL is configured
    import config
    selenium_grid_url = config.SELENIUM_GRID_URL
    
    # Always import selenium
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.remote.webdriver import WebDriver as RemoteWebDriver
    except ImportError:
        print("❌ Selenium not installed. Please install:")
        print("   pip install selenium")
        return None
    
    driver = None
    try:
        # Step 1: Initialize browser
        print("\n=== Upstox Automated Authentication ===")
        print("Step 1: Initializing browser...")
        
        if selenium_grid_url:
            # Use Selenium Grid (remote WebDriver)
            print(f"   Using Selenium Grid: {selenium_grid_url}")
            chrome_options = Options()
            if headless_mode:
                chrome_options.add_argument('--headless=new')
            # Selenium Grid handles these options automatically
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            
            try:
                driver = webdriver.Remote(
                    command_executor=selenium_grid_url,
                    options=chrome_options
                )
                print("   ✅ Connected to Selenium Grid")
            except Exception as e:
                print(f"❌ Failed to connect to Selenium Grid: {e}")
                print(f"   Grid URL: {selenium_grid_url}")
                print("   Make sure the Selenium service is running")
                return None
        else:
            # Use local Chrome (fallback for local development)
            print("   Using local Chrome driver")
            if headless_mode:
                print("   Running in headless mode")
            else:
                print("   Running with visible browser window")
            
            # Try undetected_chromedriver first (for local dev)
            try:
                import undetected_chromedriver as uc
                options = uc.ChromeOptions()
                if headless_mode:
                    options.add_argument('--headless=new')
                options.add_argument('--no-sandbox')
                options.add_argument('--disable-dev-shm-usage')
                driver = uc.Chrome(options=options)
                print("   ✅ Initialized with undetected_chromedriver")
            except ImportError:
                # Fall back to regular Selenium
                chrome_options = Options()
                if headless_mode:
                    chrome_options.add_argument('--headless=new')
                chrome_options.add_argument('--no-sandbox')
                chrome_options.add_argument('--disable-dev-shm-usage')
                chrome_options.add_argument('--disable-gpu')
                try:
                    driver = webdriver.Chrome(options=chrome_options)
                    print("   ✅ Initialized with Selenium ChromeDriver")
                except Exception as e:
                    print(f"❌ Failed to initialize Chrome driver: {e}")
                    print("   💡 For Docker: Set SELENIUM_GRID_URL=http://selenium:4444/wd/hub")
                    print("   💡 For local: Install ChromeDriver or use undetected-chromedriver")
                    return None
            except Exception as e:
                print(f"❌ Failed to initialize Chrome with undetected_chromedriver: {e}")
                print("   Falling back to regular Selenium...")
                chrome_options = Options()
                if headless_mode:
                    chrome_options.add_argument('--headless=new')
                chrome_options.add_argument('--no-sandbox')
                chrome_options.add_argument('--disable-dev-shm-usage')
                chrome_options.add_argument('--disable-gpu')
                try:
                    driver = webdriver.Chrome(options=chrome_options)
                    print("   ✅ Initialized with Selenium ChromeDriver (fallback)")
                except Exception as e2:
                    print(f"❌ Failed to initialize Chrome driver: {e2}")
                    return None
        
        # Step 2: Navigate to login page
        print("Step 2: Opening Upstox login page...")
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": "vrp_scanner",
        }
        qs = urllib.parse.urlencode(params)
        login_url = f"https://api.upstox.com/v2/login/authorization/dialog?{qs}"
        
        driver.get(login_url)
        time.sleep(3)  # Wait for page to load
        
        # Step 2.5: Auto-fill mobile number if configured
        import config
        mobile_number = config.UPSTOX_MOBILE_NUMBER
        
        if mobile_number:
            print("Step 2.5: Auto-filling mobile number...")
            try:
                from selenium.webdriver.support.ui import WebDriverWait
                from selenium.webdriver.support import expected_conditions as EC
                from selenium.webdriver.common.by import By
                
                wait = WebDriverWait(driver, 10)
                
                # Try to find mobile number input field using Upstox's specific ID
                time.sleep(2)  # Wait for page to load
                
                mobile_input = None
                try:
                    # Use the specific Upstox mobile number field ID
                    mobile_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input#mobileNum")))
                except:
                    # Fallback to generic selector if ID changes
                    try:
                        mobile_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='text'][maxlength='10']")))
                    except:
                        pass
                
                if mobile_input:
                    try:
                        mobile_input.clear()
                        mobile_input.send_keys(mobile_number)
                        print(f"   ✅ Mobile number filled: {mobile_number[:3]}***{mobile_number[-3:]}")
                    except Exception as e:
                        print(f"   ⚠️  Error filling mobile number: {e}")
                        print("   Please enter mobile number manually")
                    
                    # Try to find and click "Get OTP" button
                    otp_button = None
                    
                    # Try XPath first (text-based search)
                    try:
                        otp_button = driver.find_element(By.XPATH, "//button[contains(text(), 'Get OTP')]")
                    except:
                        try:
                            otp_button = driver.find_element(By.XPATH, "//button[contains(text(), 'OTP')]")
                        except:
                            pass
                    
                    # Fallback to CSS selectors
                    if not otp_button:
                        try:
                            otp_button = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
                        except:
                            try:
                                # Try to find any button near the mobile input
                                buttons = driver.find_elements(By.CSS_SELECTOR, "button")
                                for btn in buttons:
                                    btn_text = btn.text.strip().upper()
                                    if "OTP" in btn_text or "GET" in btn_text:
                                        otp_button = btn
                                        break
                            except:
                                pass
                    
                    if otp_button and otp_button.is_displayed():
                        otp_button.click()
                        print("   ✅ Clicked 'Get OTP' button")
                        time.sleep(3)  # Wait for OTP to be sent
                        
                        # Step 2.6: Auto-fill OTP if TOTP is configured
                        totp_key = config.UPSTOX_TOTP_KEY
                        if totp_key:
                            print("Step 2.6: Auto-filling OTP using TOTP...")
                            try:
                                import pyotp
                                
                                # Generate TOTP code
                                totp = pyotp.TOTP(totp_key)
                                otp_code = totp.now()
                                print(f"   Generated TOTP code: {otp_code}")
                                
                                # Wait for OTP input field to appear
                                otp_wait = WebDriverWait(driver, 10)
                                
                                # Try to find OTP field using known selectors
                                otp_selectors = [
                                    "input#otpNum",  # Specific ID from Upstox
                                    "input[autocomplete='one-time-code']",
                                    "input[id*='otp' i]",
                                    "input[name*='otp' i]",
                                    "input[placeholder*='OTP' i]",
                                    "input[placeholder*='otp' i]",
                                ]
                                
                                otp_input = None
                                for selector in otp_selectors:
                                    try:
                                        otp_input = otp_wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
                                        if otp_input and otp_input.is_displayed():
                                            break
                                    except:
                                        continue
                                
                                if otp_input:
                                    otp_input.clear()
                                    otp_input.send_keys(otp_code)
                                    print(f"   ✅ OTP filled automatically")
                                    
                                    # Try to find and click submit/verify button
                                    submit_selectors = [
                                        "button[type='submit']",
                                        "//button[contains(text(), 'Verify')]",
                                        "//button[contains(text(), 'Submit')]",
                                        "//button[contains(text(), 'Continue')]",
                                    ]
                                    
                                    for selector in submit_selectors:
                                        try:
                                            if selector.startswith("//"):
                                                submit_btn = driver.find_element(By.XPATH, selector)
                                            else:
                                                submit_btn = driver.find_element(By.CSS_SELECTOR, selector)
                                            
                                            if submit_btn and submit_btn.is_displayed():
                                                submit_btn.click()
                                                print("   ✅ Clicked submit/verify button")
                                                time.sleep(3)  # Wait for PIN page to load
                                                
                                                # Step 2.7: Auto-fill PIN if configured
                                                pin = config.UPSTOX_PIN
                                                if pin:
                                                    print("Step 2.7: Auto-filling PIN...")
                                                    try:
                                                        # Wait for PIN field to appear
                                                        pin_wait = WebDriverWait(driver, 10)
                                                        
                                                        # Try to find PIN field using known selectors
                                                        pin_selectors = [
                                                            "input#pinCode",  # Specific ID from Upstox
                                                            "input[type='password'][maxlength='6']",
                                                            "input[id*='pin' i]",
                                                            "input[name*='pin' i]",
                                                            "input[autocomplete='new-password'][maxlength='6']",
                                                        ]
                                                        
                                                        pin_input = None
                                                        for selector in pin_selectors:
                                                            try:
                                                                pin_input = pin_wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
                                                                if pin_input and pin_input.is_displayed():
                                                                    break
                                                            except:
                                                                continue
                                                        
                                                        if pin_input:
                                                            pin_input.clear()
                                                            pin_input.send_keys(pin)
                                                            print(f"   ✅ PIN filled automatically")
                                                            
                                                            # Try to find and click submit/continue button
                                                            pin_submit_selectors = [
                                                                "button[type='submit']",
                                                                "//button[contains(text(), 'Continue')]",
                                                                "//button[contains(text(), 'Submit')]",
                                                                "//button[contains(text(), 'Verify')]",
                                                                "//button[contains(text(), 'Login')]",
                                                            ]
                                                            
                                                            for selector in pin_submit_selectors:
                                                                try:
                                                                    if selector.startswith("//"):
                                                                        pin_submit_btn = driver.find_element(By.XPATH, selector)
                                                                    else:
                                                                        pin_submit_btn = driver.find_element(By.CSS_SELECTOR, selector)
                                                                    
                                                                    if pin_submit_btn and pin_submit_btn.is_displayed():
                                                                        pin_submit_btn.click()
                                                                        print("   ✅ Clicked PIN submit/continue button")
                                                                        time.sleep(2)
                                                                        break
                                                                except:
                                                                    continue
                                                        else:
                                                            print("   ⚠️  Could not find PIN input field, please enter PIN manually")
                                                    except Exception as e:
                                                        print(f"   ⚠️  Error auto-filling PIN: {e}")
                                                        print("   Please enter PIN manually")
                                                else:
                                                    print("   ⚠️  UPSTOX_PIN not configured, PIN entry required manually")
                                                
                                                break
                                        except:
                                            continue
                                else:
                                    print("   ⚠️  Could not find OTP input field, please enter OTP manually")
                            except ImportError:
                                print("   ⚠️  pyotp not installed. Install with: pip install pyotp")
                                print("   Please enter OTP manually")
                            except Exception as e:
                                print(f"   ⚠️  Error auto-filling OTP: {e}")
                                print("   Please enter OTP manually")
                        else:
                            print("   ⚠️  UPSTOX_TOTP_KEY not configured, OTP entry required manually")
                            
                            # Even without TOTP, check if PIN is configured for after manual OTP entry
                            pin = config.UPSTOX_PIN
                            if pin:
                                print("   💡 PIN is configured - will auto-fill after you enter OTP manually")
                    else:
                        print("   ⚠️  Could not find 'Get OTP' button, please click manually")
                else:
                    print("   ⚠️  Could not find mobile number input field (input#mobileNum)")
                    print("   Please enter mobile number manually")
            except Exception as e:
                print(f"   ⚠️  Error auto-filling mobile number: {e}")
                print("   Continuing with manual entry...")
        
        # Check if PIN is configured for auto-fill after manual OTP
        pin = config.UPSTOX_PIN
        pin_auto_fill_enabled = bool(pin)
        totp_key = config.UPSTOX_TOTP_KEY
        
        if not headless_mode:
            if mobile_number:
                print("\n⚠️  Mobile number auto-filled. Please:")
                if not totp_key:
                    print("   1. Verify the OTP sent to your mobile")
                    print("   2. Enter the OTP when prompted")
                if pin_auto_fill_enabled:
                    print("   3. PIN will be auto-filled after OTP verification")
                else:
                    print("   3. Enter your PIN when prompted")
                print("   4. Complete the login process")
            else:
                print("\n⚠️  Please log in to Upstox in the browser window:")
                print("   1. Enter your mobile number")
                print("   2. Enter the OTP")
                if pin_auto_fill_enabled:
                    print("   3. PIN will be auto-filled")
                else:
                    print("   3. Enter your PIN")
                print("   4. Complete the login")
            print("   The script will automatically detect when you're redirected.\n")
        
        # Step 2.8: Monitor for PIN field if OTP was entered manually (without TOTP)
        # This handles the case where user manually enters OTP but PIN should be auto-filled
        if pin_auto_fill_enabled and not totp_key:
            print("Step 2.8: Monitoring for PIN field (after manual OTP entry)...")
            pin_check_start = time.time()
            pin_filled = False
            
            while time.time() - pin_check_start < 60:  # Wait up to 60 seconds for PIN field
                try:
                    # Check if PIN field appears
                    pin_selectors = [
                        "input#pinCode",
                        "input[type='password'][maxlength='6']",
                        "input[id*='pin' i]",
                    ]
                    
                    for selector in pin_selectors:
                        try:
                            pin_input = driver.find_element(By.CSS_SELECTOR, selector)
                            if pin_input and pin_input.is_displayed():
                                print("   PIN field detected, auto-filling...")
                                pin_input.clear()
                                pin_input.send_keys(pin)
                                print(f"   ✅ PIN filled automatically")
                                
                                # Try to click submit
                                try:
                                    submit_btn = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
                                    if submit_btn and submit_btn.is_displayed():
                                        submit_btn.click()
                                        print("   ✅ Clicked PIN submit button")
                                        time.sleep(2)
                                        pin_filled = True
                                        break
                                except:
                                    pass
                                
                                pin_filled = True
                                break
                        except:
                            continue
                    
                    if pin_filled:
                        break
                    
                    time.sleep(1)
                except:
                    time.sleep(1)
        
        # Step 3: Monitor for redirect URL with code parameter
        print("Step 3: Waiting for authentication and redirect...")
        print(f"   Monitoring for redirect to: {redirect_uri}")
        print(f"   Timeout: {timeout} seconds\n")
        
        start_time = time.time()
        auth_code = None
        
        # Parse redirect_uri to extract base URL for comparison
        redirect_parsed = urllib.parse.urlparse(redirect_uri)
        redirect_base = f"{redirect_parsed.scheme}://{redirect_parsed.netloc}{redirect_parsed.path}"
        
        while time.time() - start_time < timeout:
            try:
                # Check if driver session is still valid
                try:
                    current_url = driver.current_url
                except Exception as e:
                    if "invalid session" in str(e).lower() or "session" in str(type(e).__name__).lower():
                        print(f"\n⚠️  Browser session lost. This may happen if:")
                        print("   - Browser window was closed manually")
                        print("   - Browser crashed")
                        print("   - Session timed out")
                        print("\n💡 Please keep the browser window open during authentication")
                        driver.quit()
                        return None
                    raise
                
                # Check if current URL matches redirect_uri base and contains code parameter
                current_parsed = urllib.parse.urlparse(current_url)
                current_base = f"{current_parsed.scheme}://{current_parsed.netloc}{current_parsed.path}"
                
                if redirect_base in current_base or current_base in redirect_base:
                    # Parse the URL to extract the code
                    query_params = urllib.parse.parse_qs(current_parsed.query)
                    
                    if 'code' in query_params:
                        auth_code = query_params['code'][0]
                        print(f"✅ Auth code captured: {auth_code[:10]}...")
                        break
                
                # Also check if code appears in URL (fallback)
                if 'code=' in current_url:
                    query_params = urllib.parse.parse_qs(current_parsed.query)
                    if 'code' in query_params:
                        auth_code = query_params['code'][0]
                        print(f"✅ Auth code captured (fallback): {auth_code[:10]}...")
                        break
                
                time.sleep(1)
            except Exception as e:
                # Handle any other exceptions during URL monitoring
                if "invalid session" in str(e).lower():
                    print(f"\n⚠️  Browser session lost: {e}")
                    if driver:
                        try:
                            driver.quit()
                        except:
                            pass
                    return None
                # For other errors, continue monitoring
                time.sleep(1)
        
        if not auth_code:
            print(f"\n❌ Timeout: No auth code received within {timeout} seconds")
            print("   Make sure you completed the login process in the browser.")
            driver.quit()
            return None
        
        # Step 4: Exchange code for access token
        print("Step 4: Exchanging auth code for access token...")
        driver.quit()
        
        access_token = exchange_code_for_token(auth_code)
        return access_token
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        if driver:
            driver.quit()
        return None
    except Exception as e:
        print(f"\n❌ Error during automated authentication: {e}")
        import traceback
        traceback.print_exc()
        if driver:
            driver.quit()
        return None





