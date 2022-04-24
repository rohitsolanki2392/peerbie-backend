 **1. List All networks**

    curl --location --request POST 'http://127.0.0.1:8000/alpha/networks/' \   
    --header 'Authorization: Bearer <token>' 
 
**2. Create A network**

    curl --location --request POST 'http://127.0.0.1:8000/alpha/networks/' \
    --header 'Authorization: Bearer <Token>' \
    --header 'Content-Type: application/x-www-form-urlencoded' \
    --data-urlencode 'name=network_name' \
    --data-urlencode 'type=enterprise' \
    --data-urlencode 'verify=true'