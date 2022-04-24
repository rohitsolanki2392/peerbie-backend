 **1. List Current Plan of a network**

    curl --location --request GET 'http://127.0.0.1:8000/alpha/payments/transactions/active/?network=<network_id>' \
    --header 'Authorization: Bearer <token>' 