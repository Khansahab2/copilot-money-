#!/bin/bash

source .venv/Scripts/activate

uvicorn main:app --reload 
