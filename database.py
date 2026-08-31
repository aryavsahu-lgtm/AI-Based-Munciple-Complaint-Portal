"""
Database Module - MongoDB Backend
Provides a MongoDB-backed database interface that mimics the SQLite Row/Cursor API.
All existing routes continue working without changes.
"""

import os
import re
import logging
import sqlite3
from datetime import datetime
from flask import g, current_app
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure
import certifi

# Load environment variables from .env file
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Global MongoDB client (reuse across requests) ---
_mongo_client = None
_mongo_db = None
_sqlite_conn = None
_mongo_connection_failed = False


def _get_sqlite_connection():
    """Get or create a local SQLite connection for offline/dev use."""
    global _sqlite_conn
    if _sqlite_conn is None:
        db_path = os.path.join(os.getcwd(), 'complaints.db')
        _sqlite_conn = sqlite3.connect(db_path, check_same_thread=False)
        _sqlite_conn.row_factory = sqlite3.Row
        _sqlite_conn.execute("PRAGMA foreign_keys = ON")
    return _sqlite_conn


class SQLiteDBWrapper:
    """Lightweight wrapper that mimics the sqlite3 connection API for local development."""
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=None):
        return self.conn.execute(sql, params or [])

    def executemany(self, sql, params_list):
        return self.conn.executemany(sql, params_list)

    def commit(self):
        self.conn.commit()

    def close(self):
        # Keep the shared connection open for the life of the process.
        pass


def _get_mongo_connection():
    """Get or create a persistent MongoDB connection."""
    global _mongo_client, _mongo_db, _mongo_connection_failed
    
    if _mongo_connection_failed:
        raise ConnectionError("MongoDB connection previously failed; using SQLite fallback")
    
    if _mongo_db is not None:
        return _mongo_db
    
    mongo_uri = os.getenv('MONGO_URI')
    db_name = os.getenv('MONGO_DB_NAME', 'smart_complaint_system')
    
    if not mongo_uri:
        _mongo_connection_failed = True
        logger.info("No MONGO_URI configured; using SQLite fallback immediately.")
        raise ConnectionError("MONGO_URI not configured")

    use_sqlite_fallback = os.getenv('MONGO_USE_SQLITE_FALLBACK', 'true').lower() in {'1','true','yes','on'}
    if use_sqlite_fallback:
        _mongo_connection_failed = True
        logger.info("Local/dev fallback enabled; using SQLite immediately.")
        raise ConnectionError("SQLite fallback enabled")
    
    timeout_ms = int(os.getenv('MONGO_TIMEOUT_MS', '1000'))

    # Use a single fast MongoDB attempt in local/dev mode.
    attempts = []
    
    # 1. Standard Atlas connection
    attempts.append(("Standard Atlas", {
        'serverSelectionTimeoutMS': timeout_ms,
        'connectTimeoutMS': timeout_ms,
        'tlsCAFile': certifi.where()
    }))
    
    # 2. Direct Shard fallback (Bypasses SRV/DNS issues common on macOS)
    if '4l7kqvq' in mongo_uri:
        shards = "ac-vl4v8yi-shard-00-00.4l7kqvq.mongodb.net:27017,ac-vl4v8yi-shard-00-01.4l7kqvq.mongodb.net:27017,ac-vl4v8yi-shard-00-02.4l7kqvq.mongodb.net:27017"
        direct_uri = f"mongodb://Admin:Admin123@{shards}/{db_name}?ssl=true&authSource=admin&replicaSet=atlas-vl4v8yi-shard-0"
        attempts.append(("Direct Shard (Bypass SRV)", {
            'serverSelectionTimeoutMS': timeout_ms,
            'connectTimeoutMS': timeout_ms,
            'tlsAllowInvalidCertificates': True,
            'uri_override': direct_uri
        }))
    
    # 3. Aggressive Insecure fallback
    attempts.append(("Aggressive Insecure", {
        'serverSelectionTimeoutMS': timeout_ms,
        'connectTimeoutMS': timeout_ms,
        'tls': True,
        'tlsAllowInvalidCertificates': True,
        'tlsAllowInvalidHostnames': True,
        'connect': True
    }))

    last_error = None
    for name, args in attempts:
        try:
            current_uri = args.pop('uri_override', mongo_uri)
            logger.info(f"Attempting MongoDB connection: {name}")
            
            _mongo_client = MongoClient(current_uri, **args)
            _mongo_client.admin.command('ping')
            _mongo_db = _mongo_client[db_name]
            logger.info(f"✅ Connected to MongoDB database: {db_name} ({name})")
            return _mongo_db
        except Exception as e:
            msg = str(e)
            if "TLSV1_ALERT_INTERNAL_ERROR" in msg:
                logger.error(f"🚨 ALERT: MongoDB Atlas sent an 'Internal Error'. This ALMOST ALWAYS means your cluster is PAUSED or your IP is NOT whitelisted.")
                logger.error(f"👉 Please go to https://cloud.mongodb.com and ensure your cluster is 'Active' and your IP is in 'Network Access'.")
            
            logger.warning(f"❌ {name} failed: {e}")
            last_error = e
            continue
            
    _mongo_connection_failed = True
    logger.error(f"❌ All connection strategies failed. Last error: {last_error}")
    raise last_error


def get_mongo_db():
    """Returns a MongoDB database instance (public API)."""
    return _get_mongo_connection()


# --- Auto-increment ID management ---
def _next_id(collection_name):
    """Generate auto-incrementing IDs like SQLite's AUTOINCREMENT."""
    db = _get_mongo_connection()
    result = db.counters.find_one_and_update(
        {'_id': collection_name},
        {'$inc': {'seq': 1}},
        upsert=True,
        return_document=True
    )
    return result['seq']


# --- Row-like dictionary wrapper ---
class MongoRow(dict):
    """A dict subclass that supports both dict[key] and attribute access, mimicking sqlite3.Row."""
    def __getitem__(self, key):
        if isinstance(key, int):
            # Support positional index access like row[0]
            keys = list(self.keys())
            if key < len(keys):
                return super().__getitem__(keys[key])
            return None
        return super().__getitem__(key) if key in self else None
    
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError:
            raise AttributeError(key)
    
    def keys(self):
        return super().keys()


# --- Cursor-like result wrapper ---
class MongoCursor:
    """Wraps MongoDB operation results to mimic sqlite3.Cursor."""
    def __init__(self, result=None, lastrowid=None):
        self._result = result if result is not None else []
        self.lastrowid = lastrowid
        self._iter = None
    
    def fetchone(self):
        if isinstance(self._result, list):
            return self._result[0] if self._result else None
        elif isinstance(self._result, MongoRow):
            return self._result
        return None
    
    def fetchall(self):
        if isinstance(self._result, list):
            return self._result
        elif isinstance(self._result, MongoRow):
            return [self._result]
        return []
    
    def __iter__(self):
        data = self.fetchall()
        return iter(data)


# --- SQL Parser & MongoDB Translator ---
class MongoDBWrapper:
    """
    Wraps a MongoDB database to accept SQL-like queries.
    Parses common SQL patterns used in this project and translates them to MongoDB operations.
    """
    
    def __init__(self, mongo_db):
        self.db = mongo_db
        self._pending_ops = []
    
    def execute(self, sql, params=None):
        """Parse SQL and execute equivalent MongoDB operation."""
        sql = sql.strip()
        params = list(params) if params else []
        
        # Replace ? placeholders with actual values for parsing
        sql_upper = sql.upper()
        
        try:
            if sql_upper.startswith('CREATE TABLE') or sql_upper.startswith('CREATE INDEX'):
                return MongoCursor()  # MongoDB doesn't need schema creation
            
            elif sql_upper.startswith('SELECT'):
                return self._handle_select(sql, params)
            
            elif sql_upper.startswith('INSERT'):
                return self._handle_insert(sql, params)
            
            elif sql_upper.startswith('UPDATE'):
                return self._handle_update(sql, params)
            
            elif sql_upper.startswith('DELETE'):
                return self._handle_delete(sql, params)
            
            else:
                logger.warning(f"Unhandled SQL: {sql[:100]}")
                return MongoCursor()
        
        except Exception as e:
            logger.error(f"MongoDB execute error: {e}\nSQL: {sql[:200]}\nParams: {params}")
            raise
    
    def executemany(self, sql, params_list):
        """Execute SQL for multiple parameter sets."""
        for params in params_list:
            self.execute(sql, params)
    
    def commit(self):
        """No-op for MongoDB (auto-commits)."""
        pass
    
    def close(self):
        """No-op - connection managed globally."""
        pass
    
    # --- SELECT Handler ---
    def _handle_select(self, sql, params):
        """Parse SELECT queries and convert to MongoDB find/aggregate."""
        sql_clean = sql.strip()
        
        # Handle SELECT last_insert_rowid()
        if 'last_insert_rowid' in sql_clean.lower():
            last_id = g.get('_last_insert_id', 0)
            return MongoCursor([MongoRow({'last_insert_rowid()': last_id})])
        
        # Handle SELECT COUNT(*) / aggregate queries
        if self._is_aggregate_query(sql_clean):
            return self._handle_aggregate(sql_clean, params)
        
        # Parse basic SELECT
        table = self._extract_table_from_select(sql_clean)
        if not table:
            logger.warning(f"Could not extract table from SELECT: {sql_clean[:100]}")
            return MongoCursor([])
        
        # Build MongoDB query filter
        mongo_filter = self._build_filter(sql_clean, params)
        
        # Build projection
        projection = self._build_projection(sql_clean, table)
        
        # Handle JOINs
        if ' JOIN ' in sql_clean.upper():
            return self._handle_join_select(sql_clean, params)
        
        # Handle ORDER BY
        sort = self._extract_sort(sql_clean)
        
        # Handle LIMIT
        limit = self._extract_limit(sql_clean)
        
        # Handle GROUP BY
        if 'GROUP BY' in sql_clean.upper():
            return self._handle_group_by(sql_clean, params, table)
        
        # Execute find
        cursor = self.db[table].find(mongo_filter, projection)
        if sort:
            cursor = cursor.sort(sort)
        if limit:
            cursor = cursor.limit(limit)
        
        results = [MongoRow(self._clean_doc(doc)) for doc in cursor]
        return MongoCursor(results)
    
    # --- INSERT Handler ---
    def _handle_insert(self, sql, params):
        """Parse INSERT queries and convert to MongoDB insert or upsert."""
        sql_clean = sql.strip().replace('\n', ' ')
        
        # Check for ON CONFLICT (SQLite/Postgres style upsert)
        on_conflict_match = re.search(r'ON\s+CONFLICT\s*\(([^)]+)\)', sql_clean, re.IGNORECASE)
        
        # Capture the main insert part, allowing for ON CONFLICT
        match = re.match(
            r'INSERT\s+(?:OR\s+REPLACE\s+)?INTO\s+(\w+)\s*\(([^)]+)\)\s*VALUES\s*\(([^)]+)\)',
            sql_clean, re.IGNORECASE
        )
        
        if not match:
            logger.warning(f"Could not parse INSERT: {sql[:100]}")
            return MongoCursor()
        
        table = match.group(1)
        columns = [c.strip() for c in match.group(2).split(',')]
        values_part = match.group(3).split(',')
        
        # Build document
        doc = {}
        param_idx = 0
        for i, col in enumerate(columns):
            val_expr = values_part[i].strip() if i < len(values_part) else '?'
            if val_expr == '?':
                if param_idx < len(params):
                    doc[col] = params[param_idx]
                    param_idx += 1
                else:
                    doc[col] = None
            elif val_expr.upper() == 'CURRENT_TIMESTAMP':
                doc[col] = datetime.now()
            else:
                # Handle literals if any
                doc[col] = val_expr.strip("'\"")
        
        # Add ID if missing and not an upsert that might already have one
        if 'id' not in doc and not on_conflict_match:
             doc['id'] = _next_id(table)
        
        # Add timestamps if missing
        now = datetime.now()
        if 'created_at' not in doc:
            doc['created_at'] = now
        if 'updated_at' not in doc:
            doc['updated_at'] = now
        
        # Apply defaults
        doc = self._apply_defaults(table, doc)
        
        # Apply schema fixes for Atlas
        if table == 'complaints':
            if 'user_id' in doc:
                doc['user_id'] = str(doc['user_id'])
            if 'location' in doc and isinstance(doc['location'], str):
                doc['location'] = {'address': doc['location']}
            for k in ['is_escalated', 'is_authentic', 'gps_accuracy']:
                if k in doc:
                    try: doc[k] = bool(doc[k]) if k != 'gps_accuracy' else float(doc[k])
                    except: pass

        # Handle Upsert
        if on_conflict_match:
            conflict_col = on_conflict_match.group(1).strip()
            if conflict_col in doc:
                filter_val = doc[conflict_col]
                # For upserts, we usually don't want to overwrite the creation date if it exists
                # But for simplicity, we'll just set everything. 
                # Better: only set created_at if it's a new document
                self.db[table].update_one(
                    {conflict_col: filter_val},
                    {'$set': doc},
                    upsert=True
                )
                if 'id' in doc: g._last_insert_id = doc['id']
                return MongoCursor(lastrowid=doc.get('id'))

        self.db[table].insert_one(doc)
        if 'id' in doc: g._last_insert_id = doc['id']
        
        return MongoCursor(lastrowid=doc.get('id'))
    
    # --- UPDATE Handler ---
    def _handle_update(self, sql, params):
        """Parse UPDATE queries and convert to MongoDB update."""
        # Extract table name
        match = re.match(r'UPDATE\s+(\w+)\s+SET\s+(.+?)(?:\s+WHERE\s+(.+))?$', sql.strip(), re.IGNORECASE | re.DOTALL)
        if not match:
            logger.warning(f"Could not parse UPDATE: {sql[:100]}")
            return MongoCursor()
        
        table = match.group(1)
        set_clause = match.group(2).strip()
        where_clause = match.group(3).strip() if match.group(3) else None
        
        # Parse SET clause
        update_doc = {}
        inc_doc = {}
        param_idx = 0
        
        # Handle SET parts
        set_parts = self._split_set_clause(set_clause)
        for part in set_parts:
            part = part.strip()
            if '=' in part:
                col, val = part.split('=', 1)
                col = col.strip()
                val = val.strip()
                
                if val == '?':
                    update_doc[col] = params[param_idx] if param_idx < len(params) else None
                    param_idx += 1
                elif val == 'CURRENT_TIMESTAMP':
                    update_doc[col] = datetime.now()
                elif 'current_load + 1' in val.lower():
                    inc_doc['current_load'] = 1
                elif 'current_load - 1' in val.lower():
                    inc_doc['current_load'] = -1
                else:
                    update_doc[col] = val.strip("'\"")
        
        # Parse WHERE clause
        mongo_filter = {}
        if where_clause:
            remaining_params = params[param_idx:]
            mongo_filter = self._parse_where(where_clause, remaining_params)
        
        # Build update operation
        mongo_update = {}
        if update_doc:
            mongo_update['$set'] = update_doc
        if inc_doc:
            mongo_update['$inc'] = inc_doc
        
        if mongo_update:
            # Schema fix: Wrap location if updating it in complaints
            if table == 'complaints' and '$set' in mongo_update and 'location' in mongo_update['$set']:
                 if isinstance(mongo_update['$set']['location'], str):
                     mongo_update['$set']['location'] = {'address': mongo_update['$set']['location']}
            
            logger.info(f"UPDATE {table}: filter={mongo_filter}, update={mongo_update}")
            result = self.db[table].update_many(mongo_filter, mongo_update)
            logger.info(f"UPDATE result: matched={result.matched_count}, modified={result.modified_count}")
        
        return MongoCursor()
    
    # --- DELETE Handler ---
    def _handle_delete(self, sql, params):
        """Parse DELETE queries and convert to MongoDB delete."""
        match = re.match(r'DELETE\s+FROM\s+(\w+)(?:\s+WHERE\s+(.+))?', sql.strip(), re.IGNORECASE)
        if not match:
            return MongoCursor()
        
        table = match.group(1)
        where_clause = match.group(2)
        
        mongo_filter = {}
        if where_clause:
            mongo_filter = self._parse_where(where_clause, params)
        
        self.db[table].delete_many(mongo_filter)
        return MongoCursor()
    
    # --- Helper: Parse WHERE clause ---
    def _parse_where(self, where_clause, params):
        """Convert SQL WHERE clause to MongoDB filter."""
        mongo_filter = {}
        param_idx = 0
        
        # Remove leading/trailing whitespace
        where_clause = where_clause.strip()
        
        # Remove trailing ORDER BY, LIMIT, GROUP BY
        for keyword in ['ORDER BY', 'LIMIT', 'GROUP BY']:
            idx = where_clause.upper().find(keyword)
            if idx != -1:
                where_clause = where_clause[:idx].strip()
        
        # Split by AND
        conditions = re.split(r'\s+AND\s+', where_clause, flags=re.IGNORECASE)
        
        and_conditions = []
        for cond in conditions:
            cond = cond.strip()
            if not cond or cond == '1=1':
                continue
            
            # Handle OR within conditions
            if ' OR ' in cond.upper():
                or_parts = re.split(r'\s+OR\s+', cond, flags=re.IGNORECASE)
                or_conditions = []
                for op in or_parts:
                    op = op.strip().strip('()')
                    f, param_idx = self._parse_single_condition(op, params, param_idx)
                    if f:
                        or_conditions.append(f)
                if or_conditions:
                    and_conditions.append({'$or': or_conditions})
                continue
            
            # Handle IN subquery
            if 'IN (' in cond.upper() and 'SELECT' in cond.upper():
                # Complex subquery - skip for simplicity
                continue
            
            # Handle parenthesized conditions (e.g., "(title LIKE ? OR description LIKE ?)")
            if cond.startswith('(') and cond.endswith(')'):
                inner = cond[1:-1]
                if ' OR ' in inner.upper():
                    or_parts = re.split(r'\s+OR\s+', inner, flags=re.IGNORECASE)
                    or_conditions = []
                    for op in or_parts:
                        op = op.strip()
                        f, param_idx = self._parse_single_condition(op, params, param_idx)
                        if f:
                            or_conditions.append(f)
                    if or_conditions:
                        and_conditions.append({'$or': or_conditions})
                    continue
            
            f, param_idx = self._parse_single_condition(cond, params, param_idx)
            if f:
                and_conditions.append(f)
        
        if len(and_conditions) == 0:
            return {}
        elif len(and_conditions) == 1:
            return and_conditions[0]
        else:
            return {'$and': and_conditions}
    
    def _parse_single_condition(self, cond, params, param_idx):
        """Parse a single condition like 'col = ?' or 'col LIKE ?' or 'col IS NOT NULL'."""
        cond = cond.strip()
        
        # Remove table alias prefixes (c., u., s., ul., aa.)
        cond = re.sub(r'\b\w+\.(\w+)', r'\1', cond)
        
        # Handle IS NOT NULL
        match = re.match(r'(\w+)\s+IS\s+NOT\s+NULL', cond, re.IGNORECASE)
        if match:
            return {match.group(1): {'$ne': None}}, param_idx
        
        # Handle IS NULL
        match = re.match(r'(\w+)\s+IS\s+NULL', cond, re.IGNORECASE)
        if match:
            return {match.group(1): None}, param_idx
        
        # Handle LIKE
        match = re.match(r'(\w+)\s+LIKE\s+\?', cond, re.IGNORECASE)
        if match:
            col = match.group(1)
            val = params[param_idx] if param_idx < len(params) else ''
            param_idx += 1
            # Convert SQL LIKE to regex: %text% -> regex
            regex_val = val.replace('%', '.*')
            return {col: {'$regex': regex_val, '$options': 'i'}}, param_idx
        
        # Handle > or >=
        match = re.match(r'(\w+)\s*>\s*\?', cond, re.IGNORECASE)
        if match:
            col = match.group(1)
            val = params[param_idx] if param_idx < len(params) else None
            param_idx += 1
            return {col: {'$gt': val}}, param_idx
        
        match = re.match(r'(\w+)\s*>=\s*\?', cond, re.IGNORECASE)
        if match:
            col = match.group(1)
            val = params[param_idx] if param_idx < len(params) else None
            param_idx += 1
            return {col: {'$gte': val}}, param_idx
        
        # Handle = ?
        match = re.match(r'(\w+)\s*=\s*\?', cond, re.IGNORECASE)
        if match:
            col = match.group(1)
            val = params[param_idx] if param_idx < len(params) else None
            param_idx += 1
            
            # Application-specific fix for ID types
            if col in ('id', 'user_id', 'complaint_id'):
                if isinstance(val, str) and val.isdigit():
                    val = int(val)
                if col == 'user_id' and not isinstance(val, str):
                    val = str(val)
                
            return {col: val}, param_idx
        
        # Handle col = value (literal)
        match = re.match(r"(\w+)\s*=\s*'([^']*)'", cond, re.IGNORECASE)
        if match:
            return {match.group(1): match.group(2)}, param_idx
        
        match = re.match(r'(\w+)\s*=\s*(\d+)', cond, re.IGNORECASE)
        if match:
            return {match.group(1): int(match.group(2))}, param_idx
        
        return None, param_idx
    
    # --- Helper: Extract table name from SELECT ---
    def _extract_table_from_select(self, sql):
        """Extract the main table name from a SELECT statement."""
        # Handle "FROM table" or "FROM table alias"
        match = re.search(r'FROM\s+(\w+)', sql, re.IGNORECASE)
        return match.group(1) if match else None
    
    # --- Helper: Build projection ---
    def _build_projection(self, sql, table):
        """Build MongoDB projection from SELECT columns."""
        # For SELECT * or complex queries, return all fields
        match = re.match(r'SELECT\s+(.+?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if match:
            cols = match.group(1).strip()
            if cols == '*' or '.*' in cols or '(' in cols:
                return {'_id': 0}
        return {'_id': 0}
    
    # --- Helper: Build filter from full SQL ---
    def _build_filter(self, sql, params):
        """Extract WHERE clause from full SQL and build filter."""
        match = re.search(r'WHERE\s+(.+?)(?:\s+ORDER\s+BY|\s+GROUP\s+BY|\s+LIMIT|\s*$)', sql, re.IGNORECASE | re.DOTALL)
        if match:
            where = match.group(1).strip()
            return self._parse_where(where, params)
        return {}
    
    # --- Helper: Extract ORDER BY ---
    def _extract_sort(self, sql):
        """Extract ORDER BY clause and convert to MongoDB sort."""
        match = re.search(r'ORDER\s+BY\s+(.+?)(?:\s+LIMIT|\s*$)', sql, re.IGNORECASE)
        if not match:
            return None
        
        sort_clause = match.group(1).strip()
        sort_list = []
        for part in sort_clause.split(','):
            part = part.strip()
            # Remove table alias
            part = re.sub(r'\w+\.', '', part)
            if ' DESC' in part.upper():
                col = part.upper().replace(' DESC', '').strip().lower()
                sort_list.append((col, DESCENDING))
            else:
                col = part.upper().replace(' ASC', '').strip().lower()
                sort_list.append((col, ASCENDING))
        return sort_list if sort_list else None
    
    # --- Helper: Extract LIMIT ---
    def _extract_limit(self, sql):
        """Extract LIMIT value from SQL."""
        match = re.search(r'LIMIT\s+(\d+)', sql, re.IGNORECASE)
        return int(match.group(1)) if match else None
    
    # --- Helper: Check if aggregate query ---
    def _is_aggregate_query(self, sql):
        """Check if query uses aggregate functions."""
        upper = sql.upper()
        # Check for aggregate functions not inside CASE WHEN (basic check)
        has_agg = any(func in upper for func in ['COUNT(', 'SUM(', 'AVG(', 'MAX(', 'MIN('])
        has_group = 'GROUP BY' in upper
        return has_agg and not has_group
    
    # --- Helper: Handle aggregate queries ---
    def _handle_aggregate(self, sql, params):
        """Handle SELECT with COUNT/SUM/AVG without GROUP BY."""
        table = self._extract_table_from_select(sql)
        if not table:
            return MongoCursor([MongoRow({'count': 0})])
        
        mongo_filter = self._build_filter(sql, params)
        
        # Parse what aggregates are needed
        select_match = re.match(r'SELECT\s+(.+?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if not select_match:
            return MongoCursor([MongoRow({'count': 0})])
        
        select_clause = select_match.group(1)
        
        # Simple COUNT(*)
        if re.match(r'\s*COUNT\s*\(\s*\*\s*\)\s*$', select_clause, re.IGNORECASE):
            count = self.db[table].count_documents(mongo_filter)
            return MongoCursor([MongoRow({0: count, 'count': count})])
        
        # Complex aggregate with aliases
        pipeline = [{'$match': mongo_filter}] if mongo_filter else []
        
        group_stage = {'_id': None}
        result_fields = {}
        
        # Parse each aggregate expression
        parts = self._split_select_parts(select_clause)
        for part in parts:
            part = part.strip()
            alias_match = re.search(r'\s+as\s+(\w+)\s*$', part, re.IGNORECASE)
            alias = alias_match.group(1) if alias_match else None
            expr = part[:alias_match.start()].strip() if alias_match else part
            
            # COUNT(*)
            if re.match(r'COUNT\s*\(\s*\*\s*\)', expr, re.IGNORECASE):
                key = alias or 'total'
                group_stage[key] = {'$sum': 1}
            
            # COUNT(DISTINCT field)
            elif re.match(r'COUNT\s*\(\s*DISTINCT\s+(\w+)\s*\)', expr, re.IGNORECASE):
                m = re.match(r'COUNT\s*\(\s*DISTINCT\s+(\w+)\s*\)', expr, re.IGNORECASE)
                field = m.group(1)
                key = alias or 'count'
                group_stage[key] = {'$addToSet': f'${field}'}
                result_fields[key] = 'count_set'
            
            # SUM(CASE WHEN ... THEN 1 ELSE 0 END)
            elif 'CASE WHEN' in expr.upper():
                case_match = re.search(r"CASE\s+WHEN\s+(\w+)\s*=\s*'([^']+)'\s+THEN\s+1\s+ELSE\s+0\s+END", expr, re.IGNORECASE)
                if case_match:
                    field = case_match.group(1)
                    value = case_match.group(2)
                    key = alias or field
                    group_stage[key] = {'$sum': {'$cond': [{'$eq': [f'${field}', value]}, 1, 0]}}
            
            # AVG(CASE WHEN ... THEN field END)
            elif 'AVG(' in expr.upper() and 'CASE' in expr.upper():
                avg_match = re.search(r'AVG\s*\(\s*CASE\s+WHEN\s+(\w+)\s+IS\s+NOT\s+NULL\s+THEN\s+(\w+)\s+END\s*\)', expr, re.IGNORECASE)
                if avg_match:
                    cond_field = avg_match.group(1)
                    val_field = avg_match.group(2)
                    key = alias or 'avg'
                    group_stage[key] = {
                        '$avg': {
                            '$cond': [
                                {'$ne': [f'${cond_field}', None]},
                                f'${val_field}',
                                None
                            ]
                        }
                    }
            
            # AVG(field)
            elif re.match(r'AVG\s*\(\s*(\w+)\s*\)', expr, re.IGNORECASE):
                m = re.match(r'AVG\s*\(\s*(\w+)\s*\)', expr, re.IGNORECASE)
                field = m.group(1)
                key = alias or 'avg'
                group_stage[key] = {'$avg': f'${field}'}
        
        pipeline.append({'$group': group_stage})
        
        try:
            agg_result = list(self.db[table].aggregate(pipeline))
            if agg_result:
                row = agg_result[0]
                row.pop('_id', None)
                # Process special fields
                for key, ftype in result_fields.items():
                    if ftype == 'count_set' and key in row:
                        row[key] = len(row[key])
                return MongoCursor([MongoRow(row)])
            else:
                # Return zeros
                zero_row = {}
                for key in group_stage:
                    if key != '_id':
                        zero_row[key] = 0
                return MongoCursor([MongoRow(zero_row)])
        except Exception as e:
            logger.error(f"Aggregate error: {e}")
            return MongoCursor([MongoRow({})])
    
    # --- Helper: Handle GROUP BY ---
    def _handle_group_by(self, sql, params, table):
        """Handle SELECT with GROUP BY."""
        mongo_filter = self._build_filter(sql, params)
        
        # Extract GROUP BY field
        gb_match = re.search(r'GROUP\s+BY\s+(\w+)', sql, re.IGNORECASE)
        if not gb_match:
            return MongoCursor([])
        group_field = gb_match.group(1)
        
        # Extract select parts
        select_match = re.match(r'SELECT\s+(.+?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if not select_match:
            return MongoCursor([])
        
        pipeline = []
        if mongo_filter:
            pipeline.append({'$match': mongo_filter})
        
        # Build group stage
        group_stage = {'_id': f'${group_field}'}
        select_clause = select_match.group(1)
        
        # Check for COUNT(*)
        if 'COUNT(*)' in sql.upper():
            count_alias = 'count'
            alias_match = re.search(r'COUNT\s*\(\s*\*\s*\)\s+as\s+(\w+)', sql, re.IGNORECASE)
            if alias_match:
                count_alias = alias_match.group(1)
            group_stage[count_alias] = {'$sum': 1}
        
        pipeline.append({'$group': group_stage})
        
        # Handle ORDER BY
        sort = self._extract_sort(sql)
        if sort:
            sort_stage = {}
            for col, direction in sort:
                if col == group_field:
                    sort_stage['_id'] = direction
                else:
                    sort_stage[col] = direction
            if sort_stage:
                pipeline.append({'$sort': sort_stage})
        
        # Handle LIMIT
        limit = self._extract_limit(sql)
        if limit:
            pipeline.append({'$limit': limit})
        
        try:
            results = list(self.db[table].aggregate(pipeline))
            rows = []
            for r in results:
                row = {group_field: r['_id']}
                for k, v in r.items():
                    if k != '_id':
                        row[k] = v
                rows.append(MongoRow(row))
            return MongoCursor(rows)
        except Exception as e:
            logger.error(f"GROUP BY error: {e}")
            return MongoCursor([])
    
    # --- Helper: Handle JOIN queries ---
    def _handle_join_select(self, sql, params):
        """Handle SELECT with JOIN by doing lookups."""
        # For this project, the main JOINs are:
        # 1. complaints JOIN users (admin dashboard)
        # 2. chat_sessions JOIN users
        # 3. user_locations JOIN users
        
        # Extract main table and joined table
        from_match = re.search(r'FROM\s+(\w+)\s+(\w+)?', sql, re.IGNORECASE)
        join_match = re.findall(r'(?:LEFT\s+)?JOIN\s+(\w+)\s+(\w+)?\s+ON\s+([^\s]+)\s*=\s*([^\s]+)', sql, re.IGNORECASE)
        
        if not from_match:
            return MongoCursor([])
        
        main_table = from_match.group(1)
        main_alias = from_match.group(2) if from_match.group(2) else main_table
        
        # Get main collection results first
        mongo_filter = self._build_filter(sql, params)
        sort = self._extract_sort(sql)
        limit = self._extract_limit(sql)
        
        cursor = self.db[main_table].find(mongo_filter, {'_id': 0})
        if sort:
            cursor = cursor.sort(sort)
        if limit:
            cursor = cursor.limit(limit)
        
        main_docs = list(cursor)
        
        # For each join, lookup the related data
        results = []
        for doc in main_docs:
            row = self._clean_doc(doc)  # Use clean_doc to format dates/objects
            for join_table, join_alias, left_key, right_key in join_match:
                # Extract field names (remove table aliases)
                left_field = re.sub(r'\w+\.', '', left_key)
                right_field = re.sub(r'\w+\.', '', right_key)
                
                # Determine which field belongs to which table
                lookup_field = right_field if left_field in row else left_field
                local_value = row.get(left_field) or row.get(right_field)
                
                if local_value is not None:
                    joined_doc = self.db[join_table].find_one(
                        {lookup_field: local_value}, {'_id': 0}
                    )
                    # Fallback: Try int/str type conversion if not found
                    if not joined_doc:
                        if isinstance(local_value, str) and local_value.isdigit():
                             joined_doc = self.db[join_table].find_one({lookup_field: int(local_value)}, {'_id': 0})
                        elif isinstance(local_value, int):
                             joined_doc = self.db[join_table].find_one({lookup_field: str(local_value)}, {'_id': 0})
                    
                    if joined_doc:
                        joined_doc = self._clean_doc(joined_doc)  # Clean joined data too
                        # Add joined fields (with alias prefix removed)
                        for k, v in joined_doc.items():
                            if k not in row:  # Don't overwrite main table fields
                                row[k] = v
            
            results.append(MongoRow(row))
        
        return MongoCursor(results)
    
    # --- Helper: Split SET clause properly ---
    def _split_set_clause(self, set_clause):
        """Split SET clause by commas, handling nested expressions."""
        parts = []
        depth = 0
        current = ""
        for ch in set_clause:
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            elif ch == ',' and depth == 0:
                parts.append(current)
                current = ""
                continue
            current += ch
        if current.strip():
            parts.append(current)
        return parts
    
    # --- Helper: Split SELECT parts ---
    def _split_select_parts(self, select_clause):
        """Split SELECT clause by commas, handling nested expressions."""
        return self._split_set_clause(select_clause)
    
    # --- Helper: Clean MongoDB document ---
    def _clean_doc(self, doc):
        """Remove MongoDB _id and ensure standard field names."""
        if doc is None:
            return {}
        clean = {}
        for k, v in doc.items():
            if k == '_id':
                continue
            # Convert datetime back to string for SQLite compatibility
            if isinstance(v, datetime):
                clean[k] = v.strftime('%Y-%m-%d %H:%M:%S')
            # Unwrap location object
            elif k == 'location' and isinstance(v, dict) and 'address' in v:
                clean[k] = v['address']
            else:
                clean[k] = v
        return clean
    
    # --- Helper: Apply default values ---
    def _apply_defaults(self, table, doc):
        """Apply default values for missing fields based on table schema."""
        defaults = {
            'users': {
                'is_admin': False,
                'tracking_consent': False,
            },
            'complaints': {
                'status': 'Pending',
                'priority': 'Low',
                'assigned_to': 'General Administration',
                'sentiment_score': 0.5,
                'is_escalated': False,
                'is_authentic': True,
                'city': 'Raipur',
            },
            'workers': {
                'current_load': 0,
                'avg_resolution_time': 0.0,
                'performance_rating': 5.0,
                'is_active': True,
            },
            'notifications': {
                'is_read': False,
            },
            'chat_sessions': {
                'current_state': 'idle',
            },
        }
        
        if table in defaults:
            for key, default_val in defaults[table].items():
                if key not in doc or doc[key] is None:
                    doc[key] = default_val
        
        return doc


# --- Flask Integration (drop-in replacements) ---

def get_db():
    """Returns a database wrapper that mimics sqlite3.Connection."""
    if 'db' not in g:
        try:
            if _mongo_connection_failed:
                raise ConnectionError("MongoDB fallback already active")
            mongo = _get_mongo_connection()
            g.db = MongoDBWrapper(mongo)
        except Exception as e:
            logger.info(f"Using SQLite fallback for fast local access: {e}")
            g.db = SQLiteDBWrapper(_get_sqlite_connection())
    return g.db


def close_db(e=None):
    """Remove wrapper from Flask g without closing the shared SQLite connection."""
    g.pop('db', None)


def init_db():
    """Initialize a local SQLite database for development when MongoDB is unavailable."""
    try:
        db = _get_mongo_connection()
    except Exception as e:
        logger.warning(f"MongoDB unavailable; using SQLite fallback for initialization: {e}")
        conn = _get_sqlite_connection()
        conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, email TEXT UNIQUE, password TEXT, is_admin INTEGER DEFAULT 0, tracking_consent INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS complaints (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, category TEXT, description TEXT, status TEXT DEFAULT 'Pending', priority TEXT DEFAULT 'Low', assigned_to TEXT DEFAULT 'General Administration', city TEXT DEFAULT 'Raipur', sentiment_score REAL DEFAULT 0.5, is_escalated INTEGER DEFAULT 0, is_authentic INTEGER DEFAULT 1, created_at TEXT, updated_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS workers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, skill TEXT, current_load INTEGER DEFAULT 0, avg_resolution_time REAL DEFAULT 0.0, performance_rating REAL DEFAULT 5.0, is_active INTEGER DEFAULT 1, created_at TEXT, updated_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, message TEXT, is_read INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS chat_history (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, message TEXT, created_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS chat_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT UNIQUE, current_state TEXT DEFAULT 'idle', created_at TEXT, updated_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, action TEXT, details TEXT, created_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS user_locations (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, latitude REAL, longitude REAL, address TEXT, created_at TEXT)")
        conn.commit()
        logger.info("✅ SQLite database initialized.")
        return

    # Create indexes
    logger.info("Initializing database indexes...")
    index_configs = [
        (db.users, 'email', {'unique': True}),
        (db.users, 'username', {}),
        (db.complaints, 'user_id', {}),
        (db.complaints, 'category', {}),
        (db.complaints, 'status', {}),
        (db.complaints, 'ref_no', {'unique': True, 'sparse': True}),
        (db.complaints, 'city', {}),
        (db.complaints, 'priority', {}),
        (db.complaints, [('user_id', ASCENDING), ('status', ASCENDING)], {}),
        (db.complaints, 'created_at', {}),
        (db.workers, 'is_active', {}),
        (db.workers, 'skill', {}),
        (db.notifications, 'user_id', {}),
        (db.notifications, 'created_at', {}),
        (db.notifications, [('user_id', ASCENDING), ('is_read', ASCENDING)], {}),
        (db.chat_history, 'session_id', {}),
        (db.chat_sessions, 'session_id', {'unique': True}),
        (db.audit_logs, 'user_id', {}),
        (db.user_locations, [('user_id', ASCENDING), ('created_at', DESCENDING)], {})
    ]

    # Pre-cleanup for unique indexes: chat_sessions
    try:
        # Check for duplicates in chat_sessions and remove them
        # (Useful when migrating or if previous failed logic created duplicates)
        pipeline = [
            {"$group": {"_id": "$session_id", "count": {"$sum": 1}, "ids": {"$push": "$_id"}}},
            {"$match": {"count": {"$gt": 1}}}
        ]
        dupes = list(db.chat_sessions.aggregate(pipeline))
        for dupe in dupes:
            # Keep only the latest entry (the one with the highest _id or last in the list)
            to_delete = dupe['ids'][:-1]
            db.chat_sessions.delete_many({"_id": {"$in": to_delete}})
            logger.info(f"Cleaned up {len(to_delete)} duplicate chat sessions for {dupe['_id']}")
    except Exception as e:
        logger.warning(f"Pre-indexing cleanup skipped: {e}")

    for collection, keys, options in index_configs:
        try:
            collection.create_index(keys, **options)
        except Exception as e:
            # Handle IndexKeySpecsConflict (code 86) or IndexOptionsConflict (code 85)
            error_code = getattr(e, 'code', None)
            if error_code in (85, 86):
                try:
                    logger.warning(f"Index conflict on {collection.name} for {keys}. Recreating...")
                    # If keys is a string like 'email', drop_index(keys) looks for index named 'email'.
                    # We need to pass the spec list [('email', 1)] or the name 'email_1'.
                    if isinstance(keys, str):
                        collection.drop_index([(keys, ASCENDING)])
                    else:
                        collection.drop_index(keys)
                    collection.create_index(keys, **options)
                except Exception as inner_e:
                    logger.error(f"Could not resolve index conflict for {keys}: {inner_e}")
            else:
                logger.warning(f"Could not create index {keys} on {collection.name}: {e}")

    logger.info("✅ Database indexes setup complete.")
    
    # Seed admin user
    existing_admin = db.users.find_one({'username': 'admin'})
    if not existing_admin:
        admin_id = _next_id('users')
        admin_password = generate_password_hash('admin123')
        db.users.insert_one({
            'id': admin_id,
            'username': 'admin',
            'email': 'admin@complaint.com',
            'password': admin_password,
            'is_admin': True,
            'tracking_consent': False,
            'created_at': datetime.now()
        })
        logger.info("✅ Default admin user created")
    
    # Seed workers
    if db.workers.count_documents({}) == 0:
        initial_workers = [
            ('Amit Sharma', 'Road & Infrastructure', 'Zone 1 (PWD)', 28.6139, 77.2090, 0, 45.0, 4.5, '011-2345678'),
            ('Sanjay Verma', 'Waste Management', 'Municipal Ward 5', 28.6150, 77.2100, 0, 30.0, 4.8, '011-2345679'),
            ('Rajesh Gupta', 'Electricity & Street Lighting', 'North Zone (Discom)', 28.6120, 77.2080, 0, 60.0, 4.2, '011-2345680'),
            ('Meera Nair', 'Water & Sanitation', 'District Water Board', 28.6145, 77.2110, 0, 20.0, 4.9, '011-2345681'),
            ('Inspector Vijay', 'Public Safety', 'Central District Police', 28.6100, 77.2000, 0, 15.0, 4.7, '100'),
            ('Dr. Sunita', 'Environmental Issues', 'State Pollution Control', 28.6200, 77.2200, 0, 50.0, 4.4, '011-2345682'),
            ('Dr. Kapoor', 'Health Services', 'Civic Hospital Admin', 28.6250, 77.2300, 0, 25.0, 4.6, '011-2345683'),
            ('Arun Singh', 'Government Service Delays', 'E-Governance Dept', 28.6300, 77.2400, 0, 40.0, 4.3, '011-2345684')
        ]
        for name, skill, zone, lat, lon, load, avg_time, rating, contact in initial_workers:
            worker_id = _next_id('workers')
            db.workers.insert_one({
                'id': worker_id,
                'name': name,
                'skill': skill,
                'location_zone': zone,
                'latitude': lat,
                'longitude': lon,
                'current_load': load,
                'avg_resolution_time': avg_time,
                'performance_rating': rating,
                'contact': contact,
                'is_active': True,
                'created_at': datetime.now()
            })
        logger.info("✅ Initial workers seeded")
    
    logger.info("✅ MongoDB initialization complete")
