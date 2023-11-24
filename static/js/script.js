/** -----------------------Password Show & Form Validation--------------------------- */

// ====================== Get Elements by IDs ========================= //
const password = document.getElementById("enter-password"),
  passwordContainer = document.getElementById("password-container"),
  togglePassword = document.getElementById("enter-password-toggle"),
  passwordValidation = document.getElementById("password-validation"),
  cPassword = document.getElementById("c-password"),
  toggleCPassword = document.getElementById("c-password-toggle"),
  cPasswordContainer = document.getElementById("c-password-container"),
  cPasswordValidation = document.getElementById("c-password-validation"),
  form = document?.forms?.passwordForm;

// ====================== Get Elements by IDs ========================= //

// ================== Validation Functionalities ====================== //

/**
 * Function to set password error validations
 */
function setPasswordError() {
  passwordContainer.style.borderColor = "#FDA29B";
  passwordValidation.style.display = "block";

  while (passwordValidation.hasChildNodes()) {
    passwordValidation.removeChild(passwordValidation.firstChild);
  }

  let text = "";

  if (password?.validity?.valueMissing) {
    text = "*Password is required";
  } else if (password?.value?.length < 8) {
    text = "*Password should have at least 8 characters";
  }

  const validationText = document.createElement("span");
  validationText.textContent = text;
  passwordValidation.append(validationText);
}

/**
 * Function to clear password error validations
 */
function clearPasswordError() {
  passwordContainer.style.borderColor = "";
  passwordValidation.style.display = "none";
}

/**
 * Function to set confirm password error validations
 */
function setCPasswordError() {
  cPasswordContainer.style.borderColor = "#FDA29B";
  cPasswordValidation.style.display = "block";

  while (cPasswordValidation.hasChildNodes()) {
    cPasswordValidation.removeChild(cPasswordValidation.firstChild);
  }

  const validationText = document.createElement("span");
  validationText.textContent = "*Passwords doesn't match";
  cPasswordValidation.append(validationText);
}

/**
 * Function to clear confirm password error validations
 */
function clearCPasswordError() {
  cPasswordContainer.style.borderColor = "";
  cPasswordValidation.style.display = "none";
}

// ================== Validation Functionalities ====================== //

// ======================= Event Listners ============================= //

/**
 * Password Toggle Handler
 */
togglePassword.addEventListener("click", function (e) {
  const type =
    password.getAttribute("type") === "password" ? "text" : "password";
  password.setAttribute("type", type);
});

/**
 * Confirm Password Toggle Handler
 */
toggleCPassword.addEventListener("click", function (e) {
  const type =
    cPassword.getAttribute("type") === "password" ? "text" : "password";
  cPassword.setAttribute("type", type);
});

/**
 * Password Input Event Handler
 */
password.addEventListener("input", function (event) {
  if (password?.checkValidity()) {
    clearPasswordError();
  } else if (passwordValidation.style.display === "block") {
    setPasswordError();
  }
});

/**
 * Confirm Password Input Event Handler
 */
cPassword.addEventListener("input", function (e) {
  if (e.target.value === password.value) {
    clearCPasswordError();
  } else {
    setCPasswordError();
  }
});

/**
 * Form Submit
 */
form.addEventListener("submit", function (e) {
  e.preventDefault();

  if (!password?.checkValidity() || cPassword?.value !== password?.value) {
    if (!password?.checkValidity()) {
      setPasswordError();
    }

    if (cPassword?.value !== password?.value) {
      setCPasswordError();
    }
  } else {
    // ON SUCCESSFUL SUBMISSION OF FORM
    form.reset();
    // ON SUCCESSFUL SUBMISSION OF FORM
  }
});

// ======================= Event Listners ============================= //
