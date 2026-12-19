object frmCalculadora: TfrmCalculadora
  Left = 0
  Top = 0
  Caption = 'Calculadora'
  ClientHeight = 360
  ClientWidth = 420
  Color = clBtnFace
  Font.Charset = DEFAULT_CHARSET
  Font.Color = clWindowText
  Font.Height = -12
  Font.Name = 'Segoe UI'
  Font.Style = []
  OldCreateOrder = False
  Position = poScreenCenter
  OnCreate = FormCreate
  PixelsPerInch = 96
  TextHeight = 15
  object pnlTopo: TPanel
    Left = 0
    Top = 0
    Width = 420
    Height = 89
    Align = alTop
    BevelOuter = bvNone
    TabOrder = 0
    object lblStatus: TLabel
      Left = 12
      Top = 68
      Width = 3
      Height = 15
    end
    object edtVisor: TEdit
      Left = 12
      Top = 12
      Width = 396
      Height = 23
      Alignment = taRightJustify
      TabOrder = 0
      OnKeyPress = edtVisorKeyPress
    end
    object cmbOperacao: TComboBox
      Left = 12
      Top = 41
      Width = 200
      Height = 23
      Style = csDropDownList
      TabOrder = 1
    end
    object btnCalcular: TButton
      Left = 224
      Top = 40
      Width = 90
      Height = 25
      Caption = 'Calcular'
      Default = True
      TabOrder = 2
      OnClick = btnCalcularClick
    end
    object btnLimpar: TButton
      Left = 320
      Top = 40
      Width = 88
      Height = 25
      Caption = 'Limpar'
      TabOrder = 3
      OnClick = btnLimparClick
    end
  end
  object btnHistorico: TButton
    Left = 12
    Top = 324
    Width = 120
    Height = 25
    Caption = 'Historico...'
    TabOrder = 1
    OnClick = btnHistoricoClick
  end
  inline fraTeclado1: TfraTeclado
    Left = 12
    Top = 100
    Width = 396
    Height = 216
    TabOrder = 2
  end
  object Calculadora1: TCalculadora
    Operacao = toSoma
    Precisao = 6
    OnCalculou = Calculadora1Calculou
    Left = 360
    Top = 320
  end
end
