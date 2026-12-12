-- MySQL dump 10.13  Distrib 8.0.46, for Win64 (x86_64)
--
-- Host: localhost    Database: jewellery_management
-- ------------------------------------------------------
-- Server version	8.0.46

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `categories`
--

DROP TABLE IF EXISTS `categories`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `categories` (
  `category_id` int NOT NULL AUTO_INCREMENT,
  `category_name` varchar(50) NOT NULL,
  `description` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`category_id`),
  UNIQUE KEY `category_name` (`category_name`)
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `categories`
--

LOCK TABLES `categories` WRITE;
/*!40000 ALTER TABLE `categories` DISABLE KEYS */;
INSERT INTO `categories` VALUES (1,'Gold','Gold jewellery products','2026-11-24 03:59:42'),(2,'Silver','Silver jewellery products','2026-11-24 03:59:42'),(3,'Diamond','Diamond jewellery products','2026-11-24 03:59:42'),(4,'Platinum','Platinum jewellery products','2026-11-24 03:59:42'),(5,'Gemstone','Gemstone jewellery products','2026-11-24 03:59:42');
/*!40000 ALTER TABLE `categories` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `customers`
--

DROP TABLE IF EXISTS `customers`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `customers` (
  `customer_id` int NOT NULL AUTO_INCREMENT,
  `first_name` varchar(50) NOT NULL,
  `last_name` varchar(50) DEFAULT NULL,
  `phone` varchar(15) DEFAULT NULL,
  `email` varchar(100) DEFAULT NULL,
  `address` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`customer_id`),
  UNIQUE KEY `phone` (`phone`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `customers`
--

LOCK TABLES `customers` WRITE;
/*!40000 ALTER TABLE `customers` DISABLE KEYS */;
INSERT INTO `customers` VALUES (1,'Rahul','Sharma','9876543210','rahul@gmail.com','Indore','2026-11-24 03:57:40'),(2,'Priya','Verma','9876543211','priya@gmail.com','Bhopal','2026-11-24 03:57:40'),(3,'Aman','Gupta','9876543212','aman@gmail.com','Rewa','2026-11-24 03:57:40'),(5,'Pradhyum','Nagar','09301273050','wow.pradhyum@gmail.com','93 vyankatesh Nagar ext,Indore,MP,India','2026-12-11 08:17:46');
/*!40000 ALTER TABLE `customers` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Temporary view structure for view `customersalesreport`
--

DROP TABLE IF EXISTS `customersalesreport`;
/*!50001 DROP VIEW IF EXISTS `customersalesreport`*/;
SET @saved_cs_client     = @@character_set_client;
/*!50503 SET character_set_client = utf8mb4 */;
/*!50001 CREATE VIEW `customersalesreport` AS SELECT 
 1 AS `sale_id`,
 1 AS `invoice_number`,
 1 AS `customer_name`,
 1 AS `phone`,
 1 AS `sale_date`,
 1 AS `subtotal`,
 1 AS `discount_amount`,
 1 AS `tax_amount`,
 1 AS `total_amount`,
 1 AS `payment_status`*/;
SET character_set_client = @saved_cs_client;

--
-- Table structure for table `employees`
--

DROP TABLE IF EXISTS `employees`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `employees` (
  `employee_id` int NOT NULL AUTO_INCREMENT,
  `first_name` varchar(50) NOT NULL,
  `last_name` varchar(50) DEFAULT NULL,
  `phone` varchar(15) DEFAULT NULL,
  `email` varchar(100) DEFAULT NULL,
  `designation` varchar(50) NOT NULL,
  `salary` decimal(10,2) DEFAULT NULL,
  `hire_date` date DEFAULT NULL,
  `address` text,
  `status` enum('Active','Inactive') DEFAULT 'Active',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`employee_id`),
  UNIQUE KEY `phone` (`phone`),
  UNIQUE KEY `email` (`email`),
  CONSTRAINT `employees_chk_1` CHECK ((`salary` >= 0))
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `employees`
--

LOCK TABLES `employees` WRITE;
/*!40000 ALTER TABLE `employees` DISABLE KEYS */;
INSERT INTO `employees` VALUES (1,'Aarav','Sharma','9876510001','aarav@gmail.com','Manager',35000.00,'2025-01-10','Indore','Inactive','2026-11-24 04:02:35'),(2,'Riya','Verma','9876510002','riya@gmail.com','Sales Executive',22000.00,'2025-03-15','Indore','Active','2026-11-24 04:02:35'),(3,'Karan','Patel','9876510003','karan@gmail.com','Accountant',28000.00,'2025-02-20','Bhopal','Active','2026-11-24 04:02:35');
/*!40000 ALTER TABLE `employees` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `jewellery_items`
--

DROP TABLE IF EXISTS `jewellery_items`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `jewellery_items` (
  `item_id` int NOT NULL AUTO_INCREMENT,
  `item_code` varchar(30) NOT NULL,
  `item_name` varchar(100) NOT NULL,
  `category_id` int NOT NULL,
  `metal_type` varchar(30) NOT NULL,
  `purity` varchar(20) DEFAULT NULL,
  `gross_weight` decimal(10,3) NOT NULL,
  `stone_weight` decimal(10,3) DEFAULT '0.000',
  `making_charges` decimal(10,2) DEFAULT '0.00',
  `selling_price` decimal(12,2) NOT NULL,
  `stock_quantity` int DEFAULT '0',
  `description` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`item_id`),
  UNIQUE KEY `item_code` (`item_code`),
  KEY `fk_item_category` (`category_id`),
  CONSTRAINT `fk_item_category` FOREIGN KEY (`category_id`) REFERENCES `categories` (`category_id`),
  CONSTRAINT `jewellery_items_chk_1` CHECK ((`gross_weight` > 0)),
  CONSTRAINT `jewellery_items_chk_2` CHECK ((`stone_weight` >= 0)),
  CONSTRAINT `jewellery_items_chk_3` CHECK ((`making_charges` >= 0)),
  CONSTRAINT `jewellery_items_chk_4` CHECK ((`selling_price` >= 0)),
  CONSTRAINT `jewellery_items_chk_5` CHECK ((`stock_quantity` >= 0))
) ENGINE=InnoDB AUTO_INCREMENT=8 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `jewellery_items`
--

LOCK TABLES `jewellery_items` WRITE;
/*!40000 ALTER TABLE `jewellery_items` DISABLE KEYS */;
INSERT INTO `jewellery_items` VALUES (1,'GLD001','Gold Necklace',1,'Gold','22K',25.500,0.000,2500.00,175000.00,6,'Traditional gold necklace','2026-11-24 04:01:34'),(2,'SLV001','Silver Anklet',2,'Silver','925',35.000,0.000,500.00,4500.00,10,'Silver anklet','2026-11-24 04:01:34'),(3,'DIA001','Diamond Ring',3,'Gold','18K',5.500,0.500,3000.00,85000.00,2,'Gold diamond ring','2026-11-24 04:01:34'),(4,'PLT001','Platinum Bracelet',4,'Platinum','950',15.000,0.000,1800.00,95000.00,4,'Platinum bracelet','2026-11-24 04:01:34'),(5,'SLV002','Silver Necklace',2,'Silver','925',100.040,9.984,5.18,8000.00,5,'','2026-12-08 18:39:08');
/*!40000 ALTER TABLE `jewellery_items` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Temporary view structure for view `jewelleryinventory`
--

DROP TABLE IF EXISTS `jewelleryinventory`;
/*!50001 DROP VIEW IF EXISTS `jewelleryinventory`*/;
SET @saved_cs_client     = @@character_set_client;
/*!50503 SET character_set_client = utf8mb4 */;
/*!50001 CREATE VIEW `jewelleryinventory` AS SELECT 
 1 AS `item_id`,
 1 AS `item_code`,
 1 AS `item_name`,
 1 AS `category_name`,
 1 AS `metal_type`,
 1 AS `purity`,
 1 AS `gross_weight`,
 1 AS `selling_price`,
 1 AS `stock_quantity`*/;
SET character_set_client = @saved_cs_client;

--
-- Temporary view structure for view `paymentreport`
--

DROP TABLE IF EXISTS `paymentreport`;
/*!50001 DROP VIEW IF EXISTS `paymentreport`*/;
SET @saved_cs_client     = @@character_set_client;
/*!50503 SET character_set_client = utf8mb4 */;
/*!50001 CREATE VIEW `paymentreport` AS SELECT 
 1 AS `payment_id`,
 1 AS `payment_type`,
 1 AS `payment_method`,
 1 AS `amount`,
 1 AS `payment_date`,
 1 AS `transaction_reference`,
 1 AS `payment_status`*/;
SET character_set_client = @saved_cs_client;

--
-- Table structure for table `payments`
--

DROP TABLE IF EXISTS `payments`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `payments` (
  `payment_id` int NOT NULL AUTO_INCREMENT,
  `sale_id` int DEFAULT NULL,
  `purchase_id` int DEFAULT NULL,
  `payment_type` enum('Sale','Purchase') NOT NULL,
  `payment_method` enum('Cash','UPI','Card','Bank Transfer','Cheque') NOT NULL,
  `amount` decimal(12,2) NOT NULL,
  `payment_date` date NOT NULL,
  `transaction_reference` varchar(100) DEFAULT NULL,
  `payment_status` enum('Successful','Pending','Failed') DEFAULT 'Successful',
  `notes` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`payment_id`),
  KEY `fk_payment_sale` (`sale_id`),
  KEY `fk_payment_purchase` (`purchase_id`),
  CONSTRAINT `fk_payment_purchase` FOREIGN KEY (`purchase_id`) REFERENCES `purchases` (`purchase_id`),
  CONSTRAINT `fk_payment_sale` FOREIGN KEY (`sale_id`) REFERENCES `sales` (`sale_id`),
  CONSTRAINT `payments_chk_1` CHECK ((`amount` > 0)),
  CONSTRAINT `payments_chk_2` CHECK ((((`payment_type` = _utf8mb4'Sale') and (`sale_id` is not null) and (`purchase_id` is null)) or ((`payment_type` = _utf8mb4'Purchase') and (`purchase_id` is not null) and (`sale_id` is null))))
) ENGINE=InnoDB AUTO_INCREMENT=7 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `payments`
--

LOCK TABLES `payments` WRITE;
/*!40000 ALTER TABLE `payments` DISABLE KEYS */;
INSERT INTO `payments` VALUES (1,1,NULL,'Sale','UPI',178500.00,'2026-11-23','UPI-001','Successful',NULL,'2026-11-24 04:12:19'),(2,2,NULL,'Sale','Cash',40000.00,'2026-11-23','CASH-001','Successful',NULL,'2026-11-24 04:12:19'),(3,NULL,1,'Purchase','Bank Transfer',150000.00,'2026-11-20','BANK-001','Successful',NULL,'2026-11-24 04:12:19'),(4,NULL,3,'Purchase','Bank Transfer',25000.00,'2026-12-11',NULL,'Successful',NULL,'2026-12-11 05:53:52'),(5,4,NULL,'Sale','UPI',25000.00,'2026-12-11',NULL,'Successful',NULL,'2026-12-11 08:20:29'),(6,NULL,4,'Purchase','Cash',30000.00,'2026-12-11',NULL,'Successful',NULL,'2026-12-11 08:22:41');
/*!40000 ALTER TABLE `payments` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `purchase_details`
--

DROP TABLE IF EXISTS `purchase_details`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `purchase_details` (
  `purchase_detail_id` int NOT NULL AUTO_INCREMENT,
  `purchase_id` int NOT NULL,
  `item_id` int NOT NULL,
  `quantity` int NOT NULL,
  `unit_price` decimal(12,2) NOT NULL,
  `subtotal` decimal(12,2) NOT NULL,
  PRIMARY KEY (`purchase_detail_id`),
  KEY `fk_pd_purchase` (`purchase_id`),
  KEY `fk_pd_item` (`item_id`),
  CONSTRAINT `fk_pd_item` FOREIGN KEY (`item_id`) REFERENCES `jewellery_items` (`item_id`),
  CONSTRAINT `fk_pd_purchase` FOREIGN KEY (`purchase_id`) REFERENCES `purchases` (`purchase_id`),
  CONSTRAINT `purchase_details_chk_1` CHECK ((`quantity` > 0)),
  CONSTRAINT `purchase_details_chk_2` CHECK ((`unit_price` >= 0)),
  CONSTRAINT `purchase_details_chk_3` CHECK ((`subtotal` >= 0))
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `purchase_details`
--

LOCK TABLES `purchase_details` WRITE;
/*!40000 ALTER TABLE `purchase_details` DISABLE KEYS */;
INSERT INTO `purchase_details` VALUES (1,1,1,2,150000.00,300000.00),(2,2,3,1,85000.00,85000.00),(3,3,2,5,5000.00,25000.00),(4,1,1,2,150000.00,300000.00),(5,4,5,5,8000.00,40000.00);
/*!40000 ALTER TABLE `purchase_details` ENABLE KEYS */;
UNLOCK TABLES;
/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
/*!50003 CREATE*/ /*!50017 DEFINER=`root`@`localhost`*/ /*!50003 TRIGGER `after_purchase_detail_insert` AFTER INSERT ON `purchase_details` FOR EACH ROW BEGIN
    UPDATE jewellery_items
    SET stock_quantity = stock_quantity + NEW.quantity
    WHERE item_id = NEW.item_id;
END */;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

--
-- Temporary view structure for view `purchasereport`
--

DROP TABLE IF EXISTS `purchasereport`;
/*!50001 DROP VIEW IF EXISTS `purchasereport`*/;
SET @saved_cs_client     = @@character_set_client;
/*!50503 SET character_set_client = utf8mb4 */;
/*!50001 CREATE VIEW `purchasereport` AS SELECT 
 1 AS `purchase_id`,
 1 AS `invoice_number`,
 1 AS `supplier_name`,
 1 AS `employee_name`,
 1 AS `purchase_date`,
 1 AS `total_amount`,
 1 AS `payment_status`,
 1 AS `purchase_status`*/;
SET character_set_client = @saved_cs_client;

--
-- Table structure for table `purchases`
--

DROP TABLE IF EXISTS `purchases`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `purchases` (
  `purchase_id` int NOT NULL AUTO_INCREMENT,
  `supplier_id` int NOT NULL,
  `employee_id` int DEFAULT NULL,
  `invoice_number` varchar(50) NOT NULL,
  `purchase_date` date NOT NULL,
  `total_amount` decimal(12,2) NOT NULL,
  `payment_status` enum('Paid','Pending','Partial') DEFAULT 'Pending',
  `purchase_status` enum('Received','Pending','Cancelled') DEFAULT 'Pending',
  `notes` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`purchase_id`),
  UNIQUE KEY `invoice_number` (`invoice_number`),
  KEY `fk_purchase_supplier` (`supplier_id`),
  KEY `fk_purchase_employee` (`employee_id`),
  CONSTRAINT `fk_purchase_employee` FOREIGN KEY (`employee_id`) REFERENCES `employees` (`employee_id`),
  CONSTRAINT `fk_purchase_supplier` FOREIGN KEY (`supplier_id`) REFERENCES `suppliers` (`supplier_id`),
  CONSTRAINT `purchases_chk_1` CHECK ((`total_amount` >= 0))
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `purchases`
--

LOCK TABLES `purchases` WRITE;
/*!40000 ALTER TABLE `purchases` DISABLE KEYS */;
INSERT INTO `purchases` VALUES (1,1,1,'INV-001','2026-11-20',150000.00,'Paid','Received','Gold purchase','2026-11-24 04:05:26'),(2,2,2,'INV-002','2026-11-21',85000.00,'Pending','Received','Diamond purchase','2026-11-24 04:05:26'),(3,3,3,'INV-003','2026-11-22',25000.00,'Paid','Received','Silver purchase','2026-11-24 04:05:26'),(4,1,3,'INV-004','2026-12-11',40000.00,'Partial','Received',NULL,'2026-12-11 08:22:41');
/*!40000 ALTER TABLE `purchases` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `sale_details`
--

DROP TABLE IF EXISTS `sale_details`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sale_details` (
  `sale_detail_id` int NOT NULL AUTO_INCREMENT,
  `sale_id` int NOT NULL,
  `item_id` int NOT NULL,
  `quantity` int NOT NULL,
  `unit_price` decimal(12,2) NOT NULL,
  `subtotal` decimal(12,2) NOT NULL,
  PRIMARY KEY (`sale_detail_id`),
  KEY `fk_sd_sale` (`sale_id`),
  KEY `fk_sd_item` (`item_id`),
  CONSTRAINT `fk_sd_item` FOREIGN KEY (`item_id`) REFERENCES `jewellery_items` (`item_id`),
  CONSTRAINT `fk_sd_sale` FOREIGN KEY (`sale_id`) REFERENCES `sales` (`sale_id`),
  CONSTRAINT `sale_details_chk_1` CHECK ((`quantity` > 0)),
  CONSTRAINT `sale_details_chk_2` CHECK ((`unit_price` >= 0)),
  CONSTRAINT `sale_details_chk_3` CHECK ((`subtotal` >= 0))
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sale_details`
--

LOCK TABLES `sale_details` WRITE;
/*!40000 ALTER TABLE `sale_details` DISABLE KEYS */;
INSERT INTO `sale_details` VALUES (1,1,1,1,175000.00,175000.00),(2,2,3,1,85000.00,85000.00),(3,3,2,1,4500.00,4500.00),(4,1,1,1,175000.00,175000.00),(5,4,3,1,85000.00,85000.00);
/*!40000 ALTER TABLE `sale_details` ENABLE KEYS */;
UNLOCK TABLES;
/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
/*!50003 CREATE*/ /*!50017 DEFINER=`root`@`localhost`*/ /*!50003 TRIGGER `before_sale_detail_insert` BEFORE INSERT ON `sale_details` FOR EACH ROW BEGIN
    DECLARE available_stock INT;

    SELECT stock_quantity INTO available_stock
    FROM jewellery_items
    WHERE item_id = NEW.item_id;

    IF available_stock < NEW.quantity THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Insufficient stock available!';
    END IF;
END */;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;
/*!50003 SET @saved_cs_client      = @@character_set_client */ ;
/*!50003 SET @saved_cs_results     = @@character_set_results */ ;
/*!50003 SET @saved_col_connection = @@collation_connection */ ;
/*!50003 SET character_set_client  = utf8mb4 */ ;
/*!50003 SET character_set_results = utf8mb4 */ ;
/*!50003 SET collation_connection  = utf8mb4_0900_ai_ci */ ;
/*!50003 SET @saved_sql_mode       = @@sql_mode */ ;
/*!50003 SET sql_mode              = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION' */ ;
DELIMITER ;;
/*!50003 CREATE*/ /*!50017 DEFINER=`root`@`localhost`*/ /*!50003 TRIGGER `after_sale_detail_insert` AFTER INSERT ON `sale_details` FOR EACH ROW BEGIN
    UPDATE jewellery_items
    SET stock_quantity = stock_quantity - NEW.quantity
    WHERE item_id = NEW.item_id;
END */;;
DELIMITER ;
/*!50003 SET sql_mode              = @saved_sql_mode */ ;
/*!50003 SET character_set_client  = @saved_cs_client */ ;
/*!50003 SET character_set_results = @saved_cs_results */ ;
/*!50003 SET collation_connection  = @saved_col_connection */ ;

--
-- Table structure for table `sales`
--

DROP TABLE IF EXISTS `sales`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sales` (
  `sale_id` int NOT NULL AUTO_INCREMENT,
  `customer_id` int NOT NULL,
  `employee_id` int DEFAULT NULL,
  `invoice_number` varchar(50) NOT NULL,
  `sale_date` date NOT NULL,
  `subtotal` decimal(12,2) NOT NULL,
  `discount_amount` decimal(12,2) DEFAULT '0.00',
  `tax_amount` decimal(12,2) DEFAULT '0.00',
  `total_amount` decimal(12,2) NOT NULL,
  `payment_status` enum('Paid','Pending','Partial') DEFAULT 'Pending',
  `sale_status` enum('Completed','Pending','Cancelled') DEFAULT 'Completed',
  `notes` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`sale_id`),
  UNIQUE KEY `invoice_number` (`invoice_number`),
  KEY `fk_sale_customer` (`customer_id`),
  KEY `fk_sale_employee` (`employee_id`),
  CONSTRAINT `fk_sale_customer` FOREIGN KEY (`customer_id`) REFERENCES `customers` (`customer_id`),
  CONSTRAINT `fk_sale_employee` FOREIGN KEY (`employee_id`) REFERENCES `employees` (`employee_id`),
  CONSTRAINT `sales_chk_1` CHECK ((`subtotal` >= 0)),
  CONSTRAINT `sales_chk_2` CHECK ((`discount_amount` >= 0)),
  CONSTRAINT `sales_chk_3` CHECK ((`tax_amount` >= 0)),
  CONSTRAINT `sales_chk_4` CHECK ((`total_amount` >= 0))
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `sales`
--

LOCK TABLES `sales` WRITE;
/*!40000 ALTER TABLE `sales` DISABLE KEYS */;
INSERT INTO `sales` VALUES (1,1,2,'SALE-001','2026-11-23',175000.00,5000.00,8500.00,178500.00,'Paid','Completed','Gold necklace sale','2026-11-24 04:09:26'),(2,2,2,'SALE-002','2026-11-23',85000.00,2000.00,4150.00,87150.00,'Pending','Completed','Diamond ring sale','2026-11-24 04:09:26'),(3,3,3,'SALE-003','2026-11-24',4500.00,0.00,225.00,4725.00,'Partial','Completed','Silver jewellery sale','2026-11-24 04:09:26'),(4,5,3,'SALE-004','2026-12-11',85000.00,0.00,2550.00,87550.00,'Partial','Completed',NULL,'2026-12-11 08:20:29');
/*!40000 ALTER TABLE `sales` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `suppliers`
--

DROP TABLE IF EXISTS `suppliers`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `suppliers` (
  `supplier_id` int NOT NULL AUTO_INCREMENT,
  `supplier_name` varchar(100) NOT NULL,
  `contact_person` varchar(100) DEFAULT NULL,
  `phone` varchar(15) DEFAULT NULL,
  `email` varchar(100) DEFAULT NULL,
  `address` text,
  `gst_number` varchar(20) DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`supplier_id`),
  UNIQUE KEY `phone` (`phone`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `suppliers`
--

LOCK TABLES `suppliers` WRITE;
/*!40000 ALTER TABLE `suppliers` DISABLE KEYS */;
INSERT INTO `suppliers` VALUES (1,'Shree Gold Traders','Amit Jain','9876500001','shree@gmail.com','Indore','23ABCDE1234F1Z5','2026-11-24 03:58:40'),(2,'Diamond Palace','Rohit Mehta','9876500002','diamond@gmail.com','Mumbai','27ABCDE1234F1Z5','2026-11-24 03:58:40'),(3,'Silver World','Rajesh Gupta','9876500003','silver@gmail.com','Jaipur','08ABCDE1234F1Z5','2026-11-24 03:58:40');
/*!40000 ALTER TABLE `suppliers` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `users`
--

DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `users` (
  `user_id` int NOT NULL AUTO_INCREMENT,
  `username` varchar(50) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `role` enum('Admin','Employee') DEFAULT 'Employee',
  `employee_id` int DEFAULT NULL,
  `account_status` enum('Active','Inactive') DEFAULT 'Active',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `username` (`username`),
  UNIQUE KEY `employee_id` (`employee_id`),
  CONSTRAINT `fk_user_employee` FOREIGN KEY (`employee_id`) REFERENCES `employees` (`employee_id`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `users`
--

LOCK TABLES `users` WRITE;
/*!40000 ALTER TABLE `users` DISABLE KEYS */;
INSERT INTO `users` VALUES (1,'admin','TEMP_HASH_ADMIN','Admin',NULL,'Active','2026-11-24 04:03:29'),(2,'riya','TEMP_HASH_RIYA','Employee',2,'Active','2026-11-24 04:03:29'),(3,'karan','$2b$12$xWo8jiPOTovFmOY.EWA1fOy1sR8nFpw.8eXM81pIDnChM7qQ19k9m','Employee',3,'Active','2026-11-24 04:03:29');
/*!40000 ALTER TABLE `users` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Final view structure for view `customersalesreport`
--

/*!50001 DROP VIEW IF EXISTS `customersalesreport`*/;
/*!50001 SET @saved_cs_client          = @@character_set_client */;
/*!50001 SET @saved_cs_results         = @@character_set_results */;
/*!50001 SET @saved_col_connection     = @@collation_connection */;
/*!50001 SET character_set_client      = cp850 */;
/*!50001 SET character_set_results     = cp850 */;
/*!50001 SET collation_connection      = cp850_general_ci */;
/*!50001 CREATE ALGORITHM=UNDEFINED */
/*!50013 DEFINER=`root`@`localhost` SQL SECURITY DEFINER */
/*!50001 VIEW `customersalesreport` AS select `s`.`sale_id` AS `sale_id`,`s`.`invoice_number` AS `invoice_number`,concat(`c`.`first_name`,' ',`c`.`last_name`) AS `customer_name`,`c`.`phone` AS `phone`,`s`.`sale_date` AS `sale_date`,`s`.`subtotal` AS `subtotal`,`s`.`discount_amount` AS `discount_amount`,`s`.`tax_amount` AS `tax_amount`,`s`.`total_amount` AS `total_amount`,`s`.`payment_status` AS `payment_status` from (`sales` `s` join `customers` `c` on((`s`.`customer_id` = `c`.`customer_id`))) */;
/*!50001 SET character_set_client      = @saved_cs_client */;
/*!50001 SET character_set_results     = @saved_cs_results */;
/*!50001 SET collation_connection      = @saved_col_connection */;

--
-- Final view structure for view `jewelleryinventory`
--

/*!50001 DROP VIEW IF EXISTS `jewelleryinventory`*/;
/*!50001 SET @saved_cs_client          = @@character_set_client */;
/*!50001 SET @saved_cs_results         = @@character_set_results */;
/*!50001 SET @saved_col_connection     = @@collation_connection */;
/*!50001 SET character_set_client      = cp850 */;
/*!50001 SET character_set_results     = cp850 */;
/*!50001 SET collation_connection      = cp850_general_ci */;
/*!50001 CREATE ALGORITHM=UNDEFINED */
/*!50013 DEFINER=`root`@`localhost` SQL SECURITY DEFINER */
/*!50001 VIEW `jewelleryinventory` AS select `j`.`item_id` AS `item_id`,`j`.`item_code` AS `item_code`,`j`.`item_name` AS `item_name`,`c`.`category_name` AS `category_name`,`j`.`metal_type` AS `metal_type`,`j`.`purity` AS `purity`,`j`.`gross_weight` AS `gross_weight`,`j`.`selling_price` AS `selling_price`,`j`.`stock_quantity` AS `stock_quantity` from (`jewellery_items` `j` join `categories` `c` on((`j`.`category_id` = `c`.`category_id`))) */;
/*!50001 SET character_set_client      = @saved_cs_client */;
/*!50001 SET character_set_results     = @saved_cs_results */;
/*!50001 SET collation_connection      = @saved_col_connection */;

--
-- Final view structure for view `paymentreport`
--

/*!50001 DROP VIEW IF EXISTS `paymentreport`*/;
/*!50001 SET @saved_cs_client          = @@character_set_client */;
/*!50001 SET @saved_cs_results         = @@character_set_results */;
/*!50001 SET @saved_col_connection     = @@collation_connection */;
/*!50001 SET character_set_client      = cp850 */;
/*!50001 SET character_set_results     = cp850 */;
/*!50001 SET collation_connection      = cp850_general_ci */;
/*!50001 CREATE ALGORITHM=UNDEFINED */
/*!50013 DEFINER=`root`@`localhost` SQL SECURITY DEFINER */
/*!50001 VIEW `paymentreport` AS select `payments`.`payment_id` AS `payment_id`,`payments`.`payment_type` AS `payment_type`,`payments`.`payment_method` AS `payment_method`,`payments`.`amount` AS `amount`,`payments`.`payment_date` AS `payment_date`,`payments`.`transaction_reference` AS `transaction_reference`,`payments`.`payment_status` AS `payment_status` from `payments` */;
/*!50001 SET character_set_client      = @saved_cs_client */;
/*!50001 SET character_set_results     = @saved_cs_results */;
/*!50001 SET collation_connection      = @saved_col_connection */;

--
-- Final view structure for view `purchasereport`
--

/*!50001 DROP VIEW IF EXISTS `purchasereport`*/;
/*!50001 SET @saved_cs_client          = @@character_set_client */;
/*!50001 SET @saved_cs_results         = @@character_set_results */;
/*!50001 SET @saved_col_connection     = @@collation_connection */;
/*!50001 SET character_set_client      = cp850 */;
/*!50001 SET character_set_results     = cp850 */;
/*!50001 SET collation_connection      = cp850_general_ci */;
/*!50001 CREATE ALGORITHM=UNDEFINED */
/*!50013 DEFINER=`root`@`localhost` SQL SECURITY DEFINER */
/*!50001 VIEW `purchasereport` AS select `p`.`purchase_id` AS `purchase_id`,`p`.`invoice_number` AS `invoice_number`,`sp`.`supplier_name` AS `supplier_name`,`e`.`first_name` AS `employee_name`,`p`.`purchase_date` AS `purchase_date`,`p`.`total_amount` AS `total_amount`,`p`.`payment_status` AS `payment_status`,`p`.`purchase_status` AS `purchase_status` from ((`purchases` `p` join `suppliers` `sp` on((`p`.`supplier_id` = `sp`.`supplier_id`))) left join `employees` `e` on((`p`.`employee_id` = `e`.`employee_id`))) */;
/*!50001 SET character_set_client      = @saved_cs_client */;
/*!50001 SET character_set_results     = @saved_cs_results */;
/*!50001 SET collation_connection      = @saved_col_connection */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-12 11:06:44
