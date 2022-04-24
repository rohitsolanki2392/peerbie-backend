##Readme for REST API

 **1. Register a user**

    curl --location --request POST 'http://127.0.0.1:8000/alpha/accounts/signup/' \   
    --header 'Content-Type: application/json' \
              --data '{
                "phone_number": "<917012160927>",
                "password": "<password>",
                "city": "<city_uid>",
                "country": "<country_id>",
                "language": "<language_code>",

            }'


 **2. Register a user for appsumo**

    curl --location --request POST 'http://127.0.0.1:8000/alpha/accounts/signup/' \   
    --header 'Content-Type: application/json' \
              --data '{
                "phone_number": "<917012160927>",
                "password": "<password>",
                "city": "<city_uid>",
                "country": "<country_id>",
                "language": "<language_code>",
                "appsumo": "<appsumo_code>",

            }'



 **3. Register a user for with f6scode**

    curl --location --request POST 'http://127.0.0.1:8000/alpha/accounts/signup/' \   
    --header 'Content-Type: application/json' \
              --data '{
                "phone_number": "<917012160927>",
                "password": "<password>",
                "city": "<city_uid>",
                "country": "<country_id>",
                "language": "<language_code>",
                "f6s_code": "F2S6Peer",
                "payment_method": "pm_1KrmCiDaKlc16LwVnadt7bLN",

            }'

    In order to generate payment_method id
    
    
    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY
    stripe.PaymentMethod.create(
      type="card",
      card={
        "number": "4242424242424242",
        "exp_month": 4,
        "exp_year": 2023,
        "cvc": "314",
      },
    )

 **3. Generate Token**

    curl --location --request POST 'http://127.0.0.1:8000/alpha/token/' \   
    --header 'Content-Type: application/json' \
              --data '{
                "username": "<917012160927>",
                "password": "<password>",

            }'

