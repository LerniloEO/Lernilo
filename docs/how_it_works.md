```mermaid
flowchart TD
    database[DataBase]

    subgraph backend[Backend]
        usermanager[User Manager]
        api[API]
    end

    subgraph frontend[Frontend]
        communication[API Communication]
        ui[User Interface]
    end

    subgraph cli[Command Line Interface]
        user[Normal User]
        admin[Admin]
    end

    extern_admin["Admin (using Tools)"]
    usermanager --> database
    api --> usermanager
    communication --> api
    ui --> communication
    user --> api
    admin --> api
    extern_admin --> database
```